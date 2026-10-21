"""Tags de Last.fm → géneros.

Dos pasos separados a propósito:
1. Al llamar a Last.fm se guardan en ``lastfm_artist_tag`` todos los tags
   con peso ≥ MIN_WEIGHT (sin filtrar por la lista de exclusión).
2. ``rebuild_genres`` aplica la lista de exclusión (ingest/tags_excluidos.txt)
   y rellena ``dim_genre`` y ``bridge_artist_genre`` con, como mucho,
   MAX_PER_ARTIST géneros por artista. Es SQL puro: si cambias la lista, se
   recalcula en segundos sin volver a llamar a la API.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import psycopg

from .config import REPO_ROOT
from .normalize import norm_safe

MIN_WEIGHT = 10
# Lock de transacción compartido con la escritura de géneros de Spotify
# (enrich._apply_artist), para que el recálculo no choque con ella.
GENRES_LOCK_ID = 7_301_989
MAX_PER_ARTIST = 10
EXCLUSIONS_FILE = REPO_ROOT / "ingest" / "tags_excluidos.txt"


def normalize_tag(tag: str) -> str | None:
    """'Hip_Hop ' → 'hip hop'. Mantiene los guiones ('hip-hop' ≠ 'hip hop')."""
    t = norm_safe(tag.replace("_", " "))
    return t


def select_tags(raw: list[tuple[str, int]]) -> list[tuple[str, int]]:
    """Normaliza, aplica el umbral y quita duplicados (se queda el mayor peso)."""
    best: dict[str, int] = {}
    for name, weight in raw:
        tag = normalize_tag(name)
        if tag and weight >= MIN_WEIGHT and weight > best.get(tag, -1):
            best[tag] = weight
    return sorted(best.items(), key=lambda kv: (-kv[1], kv[0]))


@dataclass(frozen=True)
class Exclusions:
    exact: list[str]
    regex: list[str]


def load_exclusions(path: Path = EXCLUSIONS_FILE) -> Exclusions:
    exact, regex = [], []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("re:"):
            regex.append(line[3:].strip())
        else:
            tag = normalize_tag(line)
            if tag:
                exact.append(tag)
    return Exclusions(exact, regex)


# Filtro común: umbral, no es el nombre del artista y no está excluido.
_ALLOWED = """
    t.weight >= %(min_weight)s
    and t.tag <> a.name_norm
    and not (t.tag = any(%(exact)s::text[]))
    and not (t.tag ~ any(%(regex)s::text[]))
"""


def rebuild_genres(conn: psycopg.Connection, exclusions: Exclusions) -> int:
    """Recalcula los géneros de Last.fm. Devuelve cuántas relaciones artista–género hay."""
    params = {"min_weight": MIN_WEIGHT, "exact": exclusions.exact, "regex": exclusions.regex,
              "max_per_artist": MAX_PER_ARTIST}
    with conn.transaction():
        conn.execute("select pg_advisory_xact_lock(%s)", (GENRES_LOCK_ID,))
        conn.execute(
            f"""
            insert into dim_genre (name)
            select distinct t.tag
              from lastfm_artist_tag t join dim_artist a using (artist_key)
             where {_ALLOWED}
            on conflict (name) do nothing
            """,
            params,
        )
        conn.execute("delete from bridge_artist_genre where source = 'lastfm'")
        conn.execute(
            f"""
            insert into bridge_artist_genre (artist_key, genre_key, source, weight)
            select x.artist_key, g.genre_key, 'lastfm', x.weight
              from (
                    select t.artist_key, t.tag, t.weight,
                           row_number() over (partition by t.artist_key order by t.weight desc, t.tag) as rn
                      from lastfm_artist_tag t join dim_artist a using (artist_key)
                     where {_ALLOWED}
                   ) x
              join dim_genre g on g.name = x.tag
             where x.rn <= %(max_per_artist)s
            """,
            params,
        )
        # Géneros que ya no usa nadie (p. ej. tras ampliar la lista de exclusión)
        conn.execute(
            "delete from dim_genre g where not exists (select 1 from bridge_artist_genre b where b.genre_key = g.genre_key)"
        )
        return conn.execute("select count(*) from bridge_artist_genre where source = 'lastfm'").fetchone()[0]


def write_tags_report(conn: psycopg.Connection, path: Path, exclusions: Exclusions, top: int = 150) -> int:
    """Informe Markdown con los tags más frecuentes (para revisar la lista de exclusión)."""
    rows = conn.execute(
        """
        with artist_plays as (select artist_key, count(*) as n from fact_scrobble group by 1)
        select t.tag,
               count(*)                                      as artists,
               coalesce(sum(ap.n), 0)                        as plays,
               round(avg(t.weight))::int                     as avg_weight,
               (t.tag = any(%(exact)s::text[]) or t.tag ~ any(%(regex)s::text[])) as excluded
          from lastfm_artist_tag t
          left join artist_plays ap using (artist_key)
         where t.weight >= %(min_weight)s
         group by t.tag
         order by artists desc, plays desc, t.tag
         limit %(top)s
        """,
        {"exact": exclusions.exact, "regex": exclusions.regex, "min_weight": MIN_WEIGHT, "top": top},
    ).fetchall()
    stats = conn.execute(
        """
        select count(distinct artist_key), count(distinct tag)
          from lastfm_artist_tag where weight >= %s
        """,
        (MIN_WEIGHT,),
    ).fetchone()
    done = conn.execute(
        "select count(*) filter (where status = 'done'), count(*) from enrichment_task "
        "where entity_type = 'artist' and source = 'lastfm'"
    ).fetchone()

    def fmt(n: int) -> str:
        return f"{n:,}".replace(",", ".")

    lines = [
        f"# Tags de Last.fm: los {top} más frecuentes",
        "",
        f"Generado por `python -m sona_ingest report-tags`. Umbral: peso ≥ {MIN_WEIGHT}. "
        f"Artistas procesados: {fmt(done[0])} de {fmt(done[1])}. "
        f"Artistas con algún tag: {fmt(stats[0])}. Tags distintos: {fmt(stats[1])}.",
        "",
        "- **Artistas**: nº de artistas que tienen el tag.",
        "- **Escuchas**: suma de tus escuchas de esos artistas (un mismo scrobble cuenta en cada tag de su artista).",
        "- **Peso medio**: peso medio del tag en esos artistas (0–100 según Last.fm).",
        "- **Excluido**: sí = está en `ingest/tags_excluidos.txt` y no se usa como género.",
        "",
        "| # | Tag | Artistas | Escuchas | Peso medio | Excluido |",
        "|---:|---|---:|---:|---:|:---:|",
    ]
    for i, (tag, artists, plays, avg_weight, excluded) in enumerate(rows, 1):
        lines.append(f"| {i} | {tag} | {fmt(artists)} | {fmt(plays)} | {avg_weight} | {'sí' if excluded else ''} |")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(rows)
