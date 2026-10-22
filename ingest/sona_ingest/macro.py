"""Macrogéneros: agrupan los ~1.500 géneros de Last.fm en 12 familias.

Cómo se decide el macrogénero de cada GÉNERO:
1. Si está en ``ingest/generos_macro.csv`` (genero, macro, generico), manda el CSV.
2. Si no, por palabras clave, en orden: gana la primera regla cuyo término
   aparezca en el nombre del género. Si ninguna coincide → "Otros".

Cómo se decide el macrogénero PRINCIPAL de cada ARTISTA:
* Se suman los pesos de sus géneros de Last.fm (bridge_artist_genre) por
  macrogénero; los marcados ``generico = si`` (pop, indie, rock… a secas)
  cuentan la mitad, para que no tapen a los más específicos.
* Gana la suma mayor; en empate, el que va antes en MACRO_ORDER.
* Sin ningún género → "Sin género" (distinto de "Otros").
Cada escucha cuenta solo en el macrogénero principal de su artista.

Se guarda en tablas (genre_macro y artist_macro_genre) para las vistas de la Fase 3.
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


def pick_main_macro(weights: list[tuple[str, float, bool]]) -> str:
    """De (macro, peso, generico) de los géneros de un artista → macro principal.
    Los genéricos cuentan la mitad; empate → orden de MACRO_ORDER."""
    if not weights:
        return NO_GENRE
    score: dict[str, float] = defaultdict(float)
    for macro, weight, generic in weights:
        score[macro] += weight * (0.5 if generic else 1.0)
    return min(score, key=lambda m: (-score[m], MACRO_ORDER.index(m)))


# ---------------------------------------------------------------------
# Base de datos
# ---------------------------------------------------------------------

def rebuild_macros(conn: psycopg.Connection, csv_rows: dict[str, MacroRow] | None = None) -> dict[str, int]:
    """Recalcula genre_macro (todos los géneros) y artist_macro_genre (todos
    los artistas). Devuelve nº de artistas por macrogénero principal."""
    csv_rows = load_macro_csv() if csv_rows is None else csv_rows
    genres = conn.execute("select genre_key, name from dim_genre").fetchall()
    genre_rows = [(k, *(lambda r: (r.macro, r.generic))(macro_for(name, csv_rows))) for k, name in genres]

    with conn.transaction():
        conn.execute("delete from genre_macro")
        with conn.cursor() as cur:
            cur.executemany("insert into genre_macro (genre_key, macro, generic) values (%s, %s, %s)", genre_rows)

        # Puntuación por artista y macro, con el desempate por orden de visualización
        # (sort_order de macro_genre). Solo géneros de Last.fm, que traen peso.
        conn.execute("delete from artist_macro_genre")
        conn.execute(
            """
            insert into artist_macro_genre (artist_key, macro, score)
            select artist_key, macro, score
              from (
                    select s.artist_key, s.macro, s.score,
                           row_number() over (partition by s.artist_key order by s.score desc, mg.sort_order) as rn
                      from (
                            select b.artist_key, gm.macro,
                                   sum(b.weight * case when gm.generic then 0.5 else 1.0 end) as score
                              from bridge_artist_genre b
                              join genre_macro gm using (genre_key)
                             where b.source = 'lastfm' and b.weight is not null
                             group by b.artist_key, gm.macro
                           ) s
                      join macro_genre mg on mg.macro = s.macro
                   ) x
             where rn = 1
            """
        )
        conn.execute(
            """
            insert into artist_macro_genre (artist_key, macro, score)
            select a.artist_key, %s, null from dim_artist a
             where not exists (select 1 from artist_macro_genre m where m.artist_key = a.artist_key)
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
        "de su artista (suma de pesos de sus tags de Last.fm por macrogénero; los marcados como genéricos en "
        "`ingest/generos_macro.csv` cuentan la mitad; en empate gana el que va antes en esta tabla).",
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
        f"**Sin género** (artistas sin tags de Last.fm útiles): {pct(plays.get(NO_GENRE, 0), total)}.",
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
        "| # | Artista | Escuchas | Macrogénero principal | Tags principales |",
        "|---:|---|---:|---|---|",
    ]
    rows = conn.execute(
        """
        with artist_plays as (select artist_key, count(*) as n from fact_scrobble group by 1)
        select a.name, ap.n, m.macro,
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
    for i, (name, n, macro, tags) in enumerate(rows, 1):
        lines.append(f"| {i} | {name} | {fmt(n)} | {macro} | {tags or '—'} |")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
