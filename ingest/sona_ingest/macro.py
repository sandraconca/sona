"""Macrogéneros: agrupan los ~1.500 géneros de Last.fm en 12 familias.

Cómo se decide el macrogénero de cada GÉNERO:
1. Si está en ``ingest/generos_macro.csv`` (genero, macro, generico), manda el CSV.
2. Si no, por palabras clave, en orden: gana la primera regla cuyo término
   aparezca en el nombre del género. Si ninguna coincide → "Otros".

Cómo se decide el macrogénero PRINCIPAL de cada ARTISTA, por prioridad:
1. Manual: ``ingest/artistas_macro.csv`` (artista, macro, nota).
2. Tags de Last.fm (bridge_artist_genre, source = 'lastfm', con peso).
3. Si el artista no tiene ningún género de Last.fm: géneros de Spotify, con
   las mismas reglas de mapeo y peso 100 cada uno (Spotify no da pesos).
Puntuación de cada macro (casos 2 y 3): suma de los pesos de los géneros
ESPECÍFICOS + la mitad del peso del género GENÉRICO más fuerte de ese macro
(los genéricos no se acumulan: "electronic" + "dance" no suman dos veces).
Gana la puntuación mayor; en empate, el que va antes en MACRO_ORDER.
Sin ningún género → "Sin género" (distinto de "Otros").
Cada escucha cuenta solo en el macrogénero principal de su artista.

Se guarda en tablas (genre_macro y artist_macro_genre, con la fuente de la
decisión en ``source``) para las vistas de la Fase 3.
"""

from __future__ import annotations

import csv
import logging
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import psycopg

from .config import REPO_ROOT

log = logging.getLogger(__name__)

MACRO_CSV = REPO_ROOT / "ingest" / "generos_macro.csv"
ARTISTS_CSV = REPO_ROOT / "ingest" / "artistas_macro.csv"
SPOTIFY_GENRE_WEIGHT = 100  # Spotify no da pesos: cada género cuenta como un tag de peso 100

# Orden de visualización (y desempate).
MACRO_ORDER = [
    "Pop",
    "Indie y alternativa",
    "Rock y punk",
    "Electrónica y baile",
    "Hip hop y rap",
    "R&B, soul y jazz",
    "Folk, country y cantautor",
    "Latina, urbana y flamenco",
    "Ambient, experimental y clásica",
    "Bandas sonoras y musicales",
    "Reggae y músicas del mundo",
    "Otros",
]
NO_GENRE = "Sin género"
OTHER = "Otros"

# Reglas por palabra clave, en ORDEN DE APLICACIÓN (gana la primera que
# coincida). Ojo: este orden no es el de visualización.
KEYWORD_RULES: list[tuple[str, list[str]]] = [
    ("Latina, urbana y flamenco", ["latin", "latino", "reggaeton", "perreo", "urbano", "bachata", "cumbia",
                                   "salsa", "flamenco", "rumba"]),
    ("Hip hop y rap", ["rap", "hip-hop", "hip hop", "hiphop", "trap", "drill", "grime", "boom bap"]),
    ("R&B, soul y jazz", ["rnb", "r&b", "soul", "funk", "jazz", "blues", "gospel"]),
    ("Folk, country y cantautor", ["folk", "country", "americana", "bluegrass", "cantautor", "songwriter"]),
    ("Rock y punk", ["rock", "punk", "metal", "emo", "hardcore", "grunge", "shoegaze"]),
    ("Electrónica y baile", ["electro", "house", "techno", "trance", "bass", "step", "club", "edm", "idm",
                             "rave", "disco", "garage", "synthwave"]),
    ("Ambient, experimental y clásica", ["ambient", "classical", "drone", "neoclassical", "orchestral", "piano"]),
    ("Bandas sonoras y musicales", ["soundtrack", "score", "musical", "video game"]),
    ("Reggae y músicas del mundo", ["reggae", "dub", "ska", "world", "afro", "bossa"]),
    ("Indie y alternativa", ["indie", "alternative", "lo-fi", "lofi", "bedroom", "dream"]),
    ("Pop", ["pop"]),
]


# Palabras clave que solo cuentan al INICIO de una palabra, porque como
# subcadena dan falsos positivos: "emo" en "sanremo", "ska" en "alaska",
# "dub" en "dubai". El resto vale como subcadena ("pop" en "synthpop",
# "step" en "dubstep").
WORD_START_ONLY = {"emo", "ska", "dub"}


def _keyword_in(word: str, genre: str) -> bool:
    if word in WORD_START_ONLY:
        return re.search(rf"(?<![a-z0-9]){re.escape(word)}", genre) is not None
    return word in genre


def keyword_macro(genre: str) -> str:
    """Macrogénero por palabras clave (sin mayúsculas); gana la primera regla."""
    g = genre.casefold()
    for macro, words in KEYWORD_RULES:
        if any(_keyword_in(w, g) for w in words):
            return macro
    return OTHER


@dataclass(frozen=True)
class MacroRow:
    macro: str
    generic: bool


def load_macro_csv(path: Path | None = None) -> dict[str, MacroRow]:
    """genero → (macro, generico). Valida que el macro sea uno de los 12."""
    path = path or MACRO_CSV
    if not path.exists():
        return {}
    lines = [ln for ln in path.read_text(encoding="utf-8-sig").splitlines()
             if ln.strip() and not ln.lstrip().startswith("#")]
    result: dict[str, MacroRow] = {}
    for i, r in enumerate(csv.DictReader(lines), 1):
        genre = (r.get("genero") or "").strip().casefold()
        macro = (r.get("macro") or "").strip()
        if not genre:
            continue
        if macro not in MACRO_ORDER:
            raise ValueError(f"generos_macro.csv fila {i}: macro '{macro}' no válido. Usa uno de: {', '.join(MACRO_ORDER)}")
        generic = (r.get("generico") or "").strip().lower() in ("si", "sí", "s", "yes", "true", "1", "x")
        result[genre] = MacroRow(macro, generic)
    return result


def macro_for(genre: str, csv_rows: dict[str, MacroRow]) -> MacroRow:
    row = csv_rows.get(genre.casefold())
    return row or MacroRow(keyword_macro(genre), False)


def macro_scores(weights: list[tuple[str, float, bool]]) -> dict[str, float]:
    """(macro, peso, generico) → puntuación por macro: suma de los específicos
    + la mitad del genérico de más peso (los genéricos no se acumulan)."""
    specific: dict[str, float] = defaultdict(float)
    generic_max: dict[str, float] = defaultdict(float)
    for macro, weight, generic in weights:
        if generic:
            generic_max[macro] = max(generic_max[macro], weight)
        else:
            specific[macro] += weight
    return {m: specific[m] + generic_max[m] * 0.5 for m in set(specific) | set(generic_max)}


def pick_main_macro(weights: list[tuple[str, float, bool]]) -> str:
    """De (macro, peso, generico) de los géneros de un artista → macro principal.
    Empate → orden de MACRO_ORDER."""
    if not weights:
        return NO_GENRE
    score = macro_scores(weights)
    return min(score, key=lambda m: (-score[m], MACRO_ORDER.index(m)))


def load_artist_csv(path: Path | None = None) -> list[tuple[str, str, str | None]]:
    """artistas_macro.csv → [(artista, macro, nota)], validando el macro."""
    path = path or ARTISTS_CSV
    if not path.exists():
        return []
    lines = [ln for ln in path.read_text(encoding="utf-8-sig").splitlines()
             if ln.strip() and not ln.lstrip().startswith("#")]
    rows = []
    for i, r in enumerate(csv.DictReader(lines), 1):
        artist = (r.get("artista") or "").strip()
        macro = (r.get("macro") or "").strip()
        if not artist:
            continue
        if macro not in MACRO_ORDER:
            raise ValueError(f"artistas_macro.csv fila {i}: macro '{macro}' no válido. Usa uno de: {', '.join(MACRO_ORDER)}")
        rows.append((artist, macro, (r.get("nota") or "").strip() or None))
    return rows


# ---------------------------------------------------------------------
# Base de datos
# ---------------------------------------------------------------------

def rebuild_macros(conn: psycopg.Connection, csv_rows: dict[str, MacroRow] | None = None,
                   artist_rows: list[tuple[str, str, str | None]] | None = None) -> dict[str, int]:
    """Recalcula genre_macro (todos los géneros) y artist_macro_genre (todos
    los artistas). Devuelve nº de artistas por macrogénero principal."""
    from .normalize import norm_safe

    csv_rows = load_macro_csv() if csv_rows is None else csv_rows
    artist_rows = load_artist_csv() if artist_rows is None else artist_rows
    manual = []
    for name, macro, _note in artist_rows:
        row = conn.execute("select artist_key from dim_artist where name_norm = %s", (norm_safe(name),)).fetchone()
        if row:
            manual.append((row[0], macro))
        else:
            log.warning("artistas_macro.csv: el artista '%s' no existe en tus escuchas; se ignora.", name)
    genres = conn.execute("select genre_key, name from dim_genre").fetchall()
    genre_rows = [(k, *(lambda r: (r.macro, r.generic))(macro_for(name, csv_rows))) for k, name in genres]

    with conn.transaction():
        conn.execute("delete from genre_macro")
        with conn.cursor() as cur:
            cur.executemany("insert into genre_macro (genre_key, macro, generic) values (%s, %s, %s)", genre_rows)

        conn.execute("delete from artist_macro_genre")
        # 1. Manual (artistas_macro.csv)
        with conn.cursor() as cur:
            cur.executemany(
                "insert into artist_macro_genre (artist_key, macro, score, source) values (%s, %s, null, 'manual') "
                "on conflict (artist_key) do update set macro = excluded.macro",
                manual,
            )
        # 2 y 3. Tags de Last.fm o, si el artista no tiene ninguno, géneros de
        # Spotify (peso fijo). Puntuación por macro = suma de específicos + la
        # mitad del genérico de más peso; empate → sort_order de macro_genre.
        conn.execute(
            """
            with g as (
                select b.artist_key, b.source, gm.macro, gm.generic,
                       coalesce(b.weight, %(spotify_weight)s) as w
                  from bridge_artist_genre b
                  join genre_macro gm using (genre_key)
                 where (b.source = 'lastfm' and b.weight is not null)
                    or (b.source = 'spotify'
                        and not exists (select 1 from bridge_artist_genre l
                                         where l.artist_key = b.artist_key and l.source = 'lastfm'))
            ),
            s as (
                select artist_key, source, macro,
                       coalesce(sum(w) filter (where not generic), 0)
                       + coalesce(max(w) filter (where generic), 0) * 0.5 as score
                  from g
                 group by artist_key, source, macro
            ),
            r as (
                select s.*, row_number() over (partition by s.artist_key order by s.score desc, mg.sort_order) as rn
                  from s join macro_genre mg using (macro)
            )
            insert into artist_macro_genre (artist_key, macro, score, source)
            select artist_key, macro, score, source from r where rn = 1
            on conflict (artist_key) do nothing
            """,
            {"spotify_weight": SPOTIFY_GENRE_WEIGHT},
        )
        # Sin ningún género
        conn.execute(
            """
            insert into artist_macro_genre (artist_key, macro, score, source)
            select a.artist_key, %s, null, null from dim_artist a
            on conflict (artist_key) do nothing
            """,
            (NO_GENRE,),
        )
    return dict(conn.execute("select macro, count(*) from artist_macro_genre group by 1").fetchall())


def write_macro_report(conn: psycopg.Connection, path: Path) -> None:
    """docs/informes/macrogeneros.md: reparto de escuchas, Otros y revisión de artistas."""
    def fmt(n) -> str:
        return f"{int(n):,}".replace(",", ".")

    def pct(n, total) -> str:
        return f"{100 * n / total:.1f} %".replace(".", ",")

    plays = dict(conn.execute(
        """
        select m.macro, count(*) from fact_scrobble f join artist_macro_genre m using (artist_key) group by 1
        """).fetchall())
    total = conn.execute("select count(*) from fact_scrobble").fetchone()[0]
    artists = dict(conn.execute("select macro, count(*) from artist_macro_genre group by 1").fetchall())

    lines = [
        "# Macrogéneros: reparto de tus escuchas",
        "",
        "Generado por `python -m sona_ingest report-macros`. Cada escucha cuenta **solo** en el macrogénero principal "
        "de su artista. Prioridad: asignación manual (`ingest/artistas_macro.csv`) → tags de Last.fm → géneros "
        "de Spotify (solo si no hay tags de Last.fm). Puntuación de cada macro: suma de los géneros específicos + "
        "la mitad del genérico más fuerte (los genéricos no se acumulan); en empate gana el que va antes en esta tabla.",
        "",
        "| Macrogénero | Escuchas | % | Artistas |",
        "|---|---:|---:|---:|",
    ]
    order = MACRO_ORDER + [NO_GENRE]
    for macro in order:
        lines.append(f"| {macro} | {fmt(plays.get(macro, 0))} | {pct(plays.get(macro, 0), total)} | {fmt(artists.get(macro, 0))} |")
    lines.append(f"| **Total** | **{fmt(sum(plays.values()))}** | **{pct(sum(plays.values()), total)}** | "
                 f"**{fmt(sum(artists.values()))}** |")

    lines += [
        "",
        f"**En Otros:** {pct(plays.get(OTHER, 0), total)} de las escuchas. "
        f"**Sin género** (artistas sin tags de Last.fm ni géneros de Spotify): {pct(plays.get(NO_GENRE, 0), total)}.",
        "",
        "## Los 30 géneros con más escuchas que caen en Otros",
        "",
        "Escuchas = escuchas de los artistas que tienen ese género (aunque su macro principal sea otro). "
        "Si alguno debería ir a otra familia, añádelo a `ingest/generos_macro.csv`.",
        "",
        "| # | Género | Escuchas | Artistas |",
        "|---:|---|---:|---:|",
    ]
    rows = conn.execute(
        """
        with artist_plays as (select artist_key, count(*) as n from fact_scrobble group by 1)
        select g.name, coalesce(sum(ap.n), 0), count(*)
          from bridge_artist_genre b
          join dim_genre g using (genre_key)
          join genre_macro gm using (genre_key)
          left join artist_plays ap using (artist_key)
         where b.source = 'lastfm' and gm.macro = %s
         group by g.name order by 2 desc, g.name limit 30
        """,
        (OTHER,),
    ).fetchall()
    for i, (name, n, a) in enumerate(rows, 1):
        lines.append(f"| {i} | {name} | {fmt(n)} | {fmt(a)} |")

    lines += [
        "",
        "## Tus 40 artistas más escuchados",
        "",
        "Para revisar que la asignación tiene sentido. Tags principales = sus 3 géneros de Last.fm con más peso.",
        "",
        "| # | Artista | Escuchas | Macrogénero principal | Fuente | Tags principales |",
        "|---:|---|---:|---|---|---|",
    ]
    rows = conn.execute(
        """
        with artist_plays as (select artist_key, count(*) as n from fact_scrobble group by 1)
        select a.name, ap.n, m.macro, coalesce(m.source, '—'),
               (select string_agg(g.name || ' (' || b.weight || ')', ', ' order by b.weight desc, g.name)
                  from (select * from bridge_artist_genre b2
                         where b2.artist_key = a.artist_key and b2.source = 'lastfm'
                         order by b2.weight desc limit 3) b
                  join dim_genre g using (genre_key))
          from artist_plays ap
          join dim_artist a using (artist_key)
          join artist_macro_genre m using (artist_key)
         order by ap.n desc limit 40
        """
    ).fetchall()
    for i, (name, n, macro, source, tags) in enumerate(rows, 1):
        lines.append(f"| {i} | {name} | {fmt(n)} | {macro} | {source} | {tags or '—'} |")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
