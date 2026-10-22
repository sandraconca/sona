"""Tags de Last.fm → géneros.

Dos pasos separados a propósito:
1. Al llamar a Last.fm se guardan en ``lastfm_artist_tag`` todos los tags
   con peso ≥ MIN_WEIGHT, sin filtrar (datos en bruto).
2. ``rebuild_genres`` decide qué es un género y cómo se llama, y rellena
   ``dim_genre`` y ``bridge_artist_genre`` (máx. MAX_PER_ARTIST por artista).
   Si cambias las reglas, se recalcula en segundos sin volver a llamar a la API.

Reglas (ficheros editables en ingest/):
* ``tags_excluidos.txt``: lo que NO es género (países y gentilicios, tags
  personales, décadas, estados de ánimo…). Admite expresiones regulares.
* Unificación por regla: dos tags son el mismo género si coinciden sin
  mayúsculas, guiones ni espacios ("hip-hop" = "hip hop" = "hiphop"). Se
  muestra la forma más frecuente (la que más artistas usan).
* ``tags_sinonimos.txt``: lo que la regla no cubre ("rnb: r&b, rhythm and
  blues"). Ahí el nombre que se muestra es el de la izquierda.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import psycopg

from .config import REPO_ROOT
from .normalize import norm_safe

MIN_WEIGHT = 10
MAX_PER_ARTIST = 10
# Lock de transacción compartido con la escritura de géneros de Spotify
# (enrich._apply_artist), para que el recálculo no choque con ella.
GENRES_LOCK_ID = 7_301_989
EXCLUSIONS_FILE = REPO_ROOT / "ingest" / "tags_excluidos.txt"
SYNONYMS_FILE = REPO_ROOT / "ingest" / "tags_sinonimos.txt"


def normalize_tag(tag: str) -> str | None:
    """'Hip_Hop ' → 'hip hop'. Mantiene los guiones ('hip-hop' ≠ 'hip hop'):
    la unificación se hace después, en group_key."""
    return norm_safe(tag.replace("_", " "))


def group_key(tag: str) -> str:
    """Clave de unificación: sin mayúsculas, guiones ni espacios."""
    return re.sub(r"[\s\-_]+", "", tag.casefold())


def select_tags(raw: list[tuple[str, int]]) -> list[tuple[str, int]]:
    """Normaliza, aplica el umbral y quita duplicados (se queda el mayor peso)."""
    best: dict[str, int] = {}
    for name, weight in raw:
        tag = normalize_tag(name)
        if tag and weight >= MIN_WEIGHT and weight > best.get(tag, -1):
            best[tag] = weight
    return sorted(best.items(), key=lambda kv: (-kv[1], kv[0]))


# ---------------------------------------------------------------------
# Ficheros de reglas
# ---------------------------------------------------------------------

def _rule_lines(path: Path) -> list[str]:
    if not path.exists():
        return []
    return [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")]


@dataclass(frozen=True)
class Exclusions:
    exact: list[str]
    regex: list[str]

    def __post_init__(self):
        object.__setattr__(self, "_keys", {group_key(e) for e in self.exact})
        object.__setattr__(self, "_patterns", [re.compile(r) for r in self.regex])

    def excludes(self, tag: str) -> bool:
        # Por clave de unificación: "seen live" excluye también "seen-live" y "seenlive".
        return group_key(tag) in self._keys or any(p.search(tag) for p in self._patterns)


def load_exclusions(path: Path = EXCLUSIONS_FILE) -> Exclusions:
    exact, regex = [], []
    for line in _rule_lines(path):
        if line.startswith("re:"):
            regex.append(line[3:].strip())
        else:
            tag = normalize_tag(line)
            if tag:
                exact.append(tag)
    return Exclusions(exact, regex)


def load_synonyms(path: Path = SYNONYMS_FILE) -> dict[str, str]:
    """'rnb: r&b, rhythm and blues' → {group_key(variante): 'rnb', …}."""
    mapping: dict[str, str] = {}
    for line in _rule_lines(path):
        if ":" not in line:
            continue
        canonical, variants = line.split(":", 1)
        canonical = normalize_tag(canonical)
        if not canonical:
            continue
        for v in [canonical, *variants.split(",")]:
            v = normalize_tag(v)
            if v:
                mapping[group_key(v)] = canonical
    return mapping


# ---------------------------------------------------------------------
# Tag → género
# ---------------------------------------------------------------------

def build_tag_map(tag_counts: list[tuple[str, int]], exclusions: Exclusions,
                  synonyms: dict[str, str]) -> dict[str, str]:
    """De cada tag en bruto (con su nº de artistas) al nombre del género.
    Los excluidos no aparecen en el resultado."""
    groups: dict[str, list[tuple[str, int]]] = defaultdict(list)
    canonical_of: dict[str, str] = {}
    for tag, n in tag_counts:
        if exclusions.excludes(tag):
            continue
        key = group_key(tag)
        if key in synonyms:
            canonical = synonyms[key]
            key = group_key(canonical)
            canonical_of[key] = canonical
        groups[key].append((tag, n))

    tag_map: dict[str, str] = {}
    for key, members in groups.items():
        # Nombre: el del fichero de sinónimos o, si no, la forma más usada.
        name = canonical_of.get(key) or sorted(members, key=lambda m: (-m[1], len(m[0]), m[0]))[0][0]
        if exclusions.excludes(name):
            continue  # p. ej. "esc" → "eurovision", y "eurovision" está excluido
        for tag, _ in members:
            tag_map[tag] = name
    return tag_map


def _tag_counts(conn: psycopg.Connection) -> list[tuple[str, int]]:
    return conn.execute(
        "select tag, count(*) from lastfm_artist_tag where weight >= %s group by tag", (MIN_WEIGHT,)
    ).fetchall()


def rebuild_genres(conn: psycopg.Connection, exclusions: Exclusions, synonyms: dict[str, str] | None = None) -> int:
    """Recalcula los géneros de Last.fm. Devuelve cuántas relaciones artista–género hay."""
    tag_map = build_tag_map(_tag_counts(conn), exclusions, synonyms or {})
    with conn.transaction():
        conn.execute("select pg_advisory_xact_lock(%s)", (GENRES_LOCK_ID,))
        conn.execute("create temp table if not exists tmp_tag_map (tag text primary key, genre text not null) "
                     "on commit drop")
        with conn.cursor() as cur:
            with cur.copy("copy tmp_tag_map (tag, genre) from stdin") as copy:
                for tag, genre in tag_map.items():
                    copy.write_row((tag, genre))

        conn.execute("insert into dim_genre (name) select distinct genre from tmp_tag_map on conflict (name) do nothing")
        conn.execute("delete from bridge_artist_genre where source = 'lastfm'")
        # Por artista: peso del género = el mayor de sus variantes; se
        # descarta el tag igual al nombre del artista; máximo 10 géneros.
        conn.execute(
            """
            insert into bridge_artist_genre (artist_key, genre_key, source, weight)
            select x.artist_key, g.genre_key, 'lastfm', x.weight
              from (
                    select y.*, row_number() over (partition by y.artist_key order by y.weight desc, y.genre) as rn
                      from (
                            select t.artist_key, m.genre, max(t.weight) as weight
                              from lastfm_artist_tag t
                              join tmp_tag_map m using (tag)
                              join dim_artist a using (artist_key)
                             where t.weight >= %(min_weight)s and t.tag <> a.name_norm
                             group by t.artist_key, m.genre
                           ) y
                   ) x
              join dim_genre g on g.name = x.genre
             where x.rn <= %(max_per_artist)s
            """,
            {"min_weight": MIN_WEIGHT, "max_per_artist": MAX_PER_ARTIST},
        )
        # Géneros que ya no usa nadie (p. ej. tras ampliar la lista de exclusión)
        conn.execute(
            "delete from dim_genre g where not exists (select 1 from bridge_artist_genre b where b.genre_key = g.genre_key)"
        )
        return conn.execute("select count(*) from bridge_artist_genre where source = 'lastfm'").fetchone()[0]


# ---------------------------------------------------------------------
# Informe
# ---------------------------------------------------------------------

def write_genres_report(conn: psycopg.Connection, path: Path, exclusions: Exclusions,
                        synonyms: dict[str, str], top: int = 150) -> int:
    """Informe Markdown con los géneros resultantes, ordenados por escuchas."""
    tag_counts = _tag_counts(conn)
    tag_map = build_tag_map(tag_counts, exclusions, synonyms)
    variants: dict[str, list[str]] = defaultdict(list)
    for tag, genre in tag_map.items():
        if tag != genre:
            variants[genre].append(tag)

    rows = conn.execute(
        """
        with artist_plays as (select artist_key, count(*) as n from fact_scrobble group by 1)
        select g.name, coalesce(sum(ap.n), 0) as plays, count(*) as artists
          from bridge_artist_genre b
          join dim_genre g using (genre_key)
          left join artist_plays ap using (artist_key)
         where b.source = 'lastfm'
         group by g.name
         order by plays desc, g.name
         limit %s
        """,
        (top,),
    ).fetchall()
    total_genres = conn.execute(
        "select count(distinct genre_key) from bridge_artist_genre where source = 'lastfm'").fetchone()[0]
    with_genre = conn.execute(
        "select count(distinct artist_key) from bridge_artist_genre where source = 'lastfm'").fetchone()[0]
    excluded = sum(1 for tag, _ in tag_counts if tag not in tag_map)

    def fmt(n: int) -> str:
        return f"{n:,}".replace(",", ".")

    lines = [
        f"# Géneros (tags de Last.fm): los {top} con más escuchas",
        "",
        f"Generado por `python -m sona_ingest report-tags`. Tags en bruto (peso ≥ {MIN_WEIGHT}): {fmt(len(tag_counts))}, "
        f"de los que {fmt(excluded)} se excluyen. Géneros resultantes: {fmt(total_genres)}. "
        f"Artistas con algún género: {fmt(with_genre)}. Máximo {MAX_PER_ARTIST} géneros por artista.",
        "",
        "- **Escuchas**: tus escuchas de los artistas con ese género (una misma escucha cuenta en cada género de su artista).",
        "- **Variantes unificadas**: tags que se han juntado en ese género (por la regla de mayúsculas, guiones y espacios, "
        "o por `ingest/tags_sinonimos.txt`).",
        "- Reglas de exclusión en `ingest/tags_excluidos.txt`. Tras editar, `rebuild-genres` y `report-tags`.",
        "",
        "| # | Género | Escuchas | Variantes unificadas |",
        "|---:|---|---:|---|",
    ]
    for i, (genre, plays, _artists) in enumerate(rows, 1):
        lines.append(f"| {i} | {genre} | {fmt(plays)} | {', '.join(sorted(variants.get(genre, [])))} |")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(rows)
