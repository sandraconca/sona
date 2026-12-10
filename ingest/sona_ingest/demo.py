"""Demo pública de Sona: foto de los datos «congelada» el 31/12/2025 (10/12/2026).

La demo es la misma web sin login que, en lugar de llamar a Supabase, lee las
respuestas de las funciones public.api_* guardadas en ficheros JSON
comprimidos (web/demo-data). Este módulo las genera en dos pasos, siempre
sobre un Postgres DESECHABLE (en GitHub Actions, con el reloj del servidor
retrasado a la fecha de corte con libfaketime, así que now() «es» el
31/12/2025 y las rachas, totales e hitos salen como entonces):

    python -m sona_ingest.demo build    --target URL   # copia de producción hasta el corte
    python -m sona_ingest.demo snapshot --target URL --out DIR

``build`` solo LEE de producción (SUPABASE_DB_URL): escuchas hasta el corte,
artistas, álbumes, canciones, géneros y las selecciones mensuales. No copia
nada personal (correo de la propietaria, tokens, playlists de Spotify,
historial ampliado, configuración). En la base desechable quita la
comprobación de propietaria para poder llamar a las api_* directamente.

``snapshot`` llama a cada api_* con todas las combinaciones de parámetros que
puede pedir la web dentro del rango de la demo y las agrupa por función (y
periodo). La clave de cada respuesta es la misma que calcula la web
(web/src/lib/demo.ts): JSON compacto con las claves ordenadas, con el ancla
de los periodos normalizada al primer día y los tops siempre con 50 puestos.
"""

from __future__ import annotations

import argparse
import gzip
import json
import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from threading import local

import psycopg

from .analytics import refresh
from .db import connect, migrate

log = logging.getLogger(__name__)

# Rango de la demo: «hoy» es el último día; se puede navegar desde FIRST_DAY.
DEMO_TODAY = date(2025, 12, 31)
FIRST_DAY = date(2023, 1, 1)
CUTOFF = "2026-01-01 00:00 Europe/Madrid"      # escuchas anteriores a esto
CLOCK_DAYS = 90                                # ventana del Reloj (web/src/lib/clock.ts)
TOP_LIMIT = 50

# Tablas que se copian, en orden de claves ajenas. fact_scrobble va aparte (con corte).
COPY_TABLES = ["dim_artist", "dim_album", "dim_track", "dim_genre", "bridge_artist_genre",
               "lastfm_artist_tag", "macro_genre", "genre_macro", "artist_macro_genre"]


# ---------------------------------------------------------------------
# 1. Base desechable con los datos hasta el corte
# ---------------------------------------------------------------------

def _columns(conn: psycopg.Connection, table: str) -> list[str]:
    """Columnas que se pueden escribir (sin las generadas), en orden."""
    rows = conn.execute(
        "select column_name from information_schema.columns "
        "where table_schema = 'public' and table_name = %s and is_generated = 'NEVER' "
        "order by ordinal_position", (table,)).fetchall()
    return [r[0] for r in rows]


def _copy(src: psycopg.Connection, dst: psycopg.Connection, table: str, where: str = "") -> int:
    cols = ", ".join(f'"{c}"' for c in _columns(dst, table))
    with src.cursor().copy(f"copy (select {cols} from public.{table} {where}) to stdout") as out, \
            dst.cursor().copy(f"copy public.{table} ({cols}) from stdin") as inp:
        for chunk in out:
            inp.write(chunk)
    return dst.execute(f"select count(*) from public.{table}").fetchone()[0]


def build(src_url: str, dst_url: str) -> None:
    with connect(dst_url) as dst:
        if dst_url == src_url or "supabase" in dst_url:
            raise SystemExit("La base de la demo tiene que ser desechable (nunca Supabase).")
        now = dst.execute("select now()").fetchone()[0]
        log.info("Reloj de la base de la demo: %s", now)
        dst.execute("drop schema if exists analytics cascade; drop schema public cascade; create schema public")
        migrate(dst)
        # Base desechable y sin datos personales: las api_* no comprueban la propietaria
        dst.execute("create or replace function public._sona_require_owner() returns void "
                    "language sql as $$ select $$")
        with connect(src_url) as src, dst.transaction():
            # Algunas las rellenan las migraciones (macrogéneros): se sustituyen por las de producción
            dst.execute("truncate " + ", ".join(f"public.{t}" for t in [*COPY_TABLES, "fact_scrobble",
                        "monthly_obsession_month", "monthly_obsession"]) + " cascade")
            for t in COPY_TABLES:
                log.info("%-22s %8d filas", t, _copy(src, dst, t))
            n = _copy(src, dst, "fact_scrobble", f"where played_at_utc < timestamptz '{CUTOFF}'")
            log.info("%-22s %8d filas (hasta el corte)", "fact_scrobble", n)
            # Selecciones mensuales (Playlists) de los meses anteriores al corte
            # (sin el mes de la fecha de corte, que en la demo está «en curso»)
            for t in ("monthly_obsession_month", "monthly_obsession"):
                log.info("%-22s %8d filas", t, _copy(src, dst, t, f"where month < date '{DEMO_TODAY:%Y-%m-01}'"))
            # Congeladas cuando tocaba (72 h después de terminar el mes), no el día
            # en que se calcularon en producción
            dst.execute("update public.monthly_obsession_month set frozen_at = "
                        "((month + interval '1 month')::timestamp + interval '72 hours') at time zone 'Europe/Madrid'")
        log.info("Refrescando analytics…")
        log.info("Analytics en %.0f s", refresh(dst))


# ---------------------------------------------------------------------
# 2. Foto de las respuestas de las api_*
# ---------------------------------------------------------------------

def period_start(period: str, d: date) -> date:
    if period == "day":
        return d
    if period == "week":
        return d - timedelta(days=d.weekday())
    if period == "month":
        return d.replace(day=1)
    return d.replace(month=1, day=1)


def _days(a: date, b: date) -> list[date]:
    return [a + timedelta(days=i) for i in range((b - a).days + 1)]


def anchors(period: str) -> list[date]:
    """Primer día de cada periodo que toca el rango de la demo."""
    return sorted({period_start(period, d) for d in _days(FIRST_DAY, DEMO_TODAY)})


def key(args: dict) -> str:
    """Igual que demoKey() en web/src/lib/demo.ts."""
    return json.dumps(args, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def calls() -> list[tuple[str, str, dict]]:
    """(fichero, función, argumentos) de todo lo que puede pedir la web."""
    T = DEMO_TODAY.isoformat()
    P = {p: [d.isoformat() for d in anchors(p)] for p in ("day", "week", "month", "year")}
    out: list[tuple[str, str, dict]] = []

    def add(fn: str, args: dict, group: str | None = None):
        out.append((f"{fn}.{group}" if group else fn, fn, args))

    # Resumen y Tops
    for p, anchs in P.items():
        for a in anchs:
            add("api_kpis", {"p_period": p, "p_anchor": a}, p)
            add("api_series", {"p_period": p, "p_anchor": a}, p)
            for e in ("artist", "album", "track"):
                # Los tops por día son los más pesados (60 MB): un fichero por año
                add("api_top", {"p_entity": e, "p_period": p, "p_anchor": a}, f"day.{a[:4]}" if p == "day" else p)
                add("api_top_insights", {"p_entity": e, "p_period": p, "p_anchor": a}, p)
            if p in ("month", "year"):
                add("api_period_song", {"p_period": p, "p_anchor": a})
    for d in _days(FIRST_DAY, DEMO_TODAY):
        add("api_obsession", {"p_anchor": d.isoformat()})
    # Calendario: años cerrados entero; si no, las 53 semanas hasta hoy
    for y in range(FIRST_DAY.year, DEMO_TODAY.year):
        first = period_start("week", date(y, 1, 1))
        last = period_start("week", date(y, 12, 31)) + timedelta(days=6)
        add("api_calendar", {"p_from": first.isoformat(), "p_to": last.isoformat()})
    add("api_calendar", {"p_from": period_start("week", DEMO_TODAY - timedelta(days=364)).isoformat(), "p_to": T})
    add("api_streaks", {})
    # Reloj
    clock_from = (DEMO_TODAY - timedelta(days=CLOCK_DAYS - 1)).isoformat()
    add("api_clock", {"p_from": clock_from, "p_to": T, "p_filter": "todos"})
    for f in ("todos", "laborables", "finde"):
        add("api_franjas", {"p_from": clock_from, "p_to": T, "p_filter": f})
    # Obsesión
    for k in ("track", "artist", "album"):
        add("api_obsession_detail", {"p_entity": k, "p_anchor": T})
        for by in ("week", "month"):
            add("api_obsession_history", {"p_entity": k, "p_by": by, "p_today": T})
    add("api_obsession_radar", {"p_anchor": T})
    add("api_loop_records", {})
    # Descubrir (semana, mes y año). Gemas y ritmo reciben el ancla tal cual:
    # el inicio de un periodo (flechas) o «hoy» (sin fecha en la URL).
    raw = sorted({*P["week"], *P["month"], *P["year"], T})
    for p in ("week", "month", "year"):
        for a in P[p]:
            add("api_discovery_kpis", {"p_period": p, "p_anchor": a}, p)
            add("api_returned_artists", {"p_period": p, "p_anchor": a}, p)
            for s in ("plays", "recent"):
                add("api_discoveries", {"p_period": p, "p_anchor": a, "p_sort": s}, p)
    for a in raw:
        add("api_hidden_gems", {"p_anchor": a})
        add("api_discovery_rhythm", {"p_anchor": a})
    for y in range(2018, DEMO_TODAY.year + 1):
        add("api_discovery_cohort", {"p_year": y})
    add("api_missed_artists", {"p_today": T})
    # Géneros (semana, mes, año y «siempre»)
    for p in ("week", "month", "year"):
        for a in P[p]:
            for fn in ("api_genre_overview", "api_microgenres", "api_genre_franjas"):
                add(fn, {"p_period": p, "p_anchor": a}, p)
    for fn in ("api_genre_overview", "api_microgenres", "api_genre_franjas"):
        add(fn, {"p_period": "all", "p_anchor": T}, "all")
    add("api_genre_river", {"p_today": T})
    # Viaje en el tiempo
    add("api_history_totals", {})
    add("api_years_overview", {"p_today": T})
    add("api_eras", {})
    add("api_milestones", {})
    for s in ("dia", "semana", "mes"):
        add("api_on_this_day", {"p_today": T, "p_scope": s})
    for y in range(2017, DEMO_TODAY.year + 1):
        add("api_release_years", {"p_year": y})
    # Playlists (solo lectura): meses y eras; el detalle de cada mes va aparte
    add("api_playlist_months", {"p_today": T})
    add("api_era_playlists", {})
    return out


# Parámetros que no van en la clave pero sí en la llamada
EXTRA = {"api_top": {"p_limit": TOP_LIMIT, "p_offset": 0}}

_tl = local()


def _run(url: str, fn: str, args: dict):
    if not hasattr(_tl, "conn"):
        _tl.conn = connect(url)
    full = {**args, **EXTRA.get(fn, {})}
    names = ", ".join(f"{k} => %({k})s" for k in full)
    return _tl.conn.execute(f"select public.{fn}({names})", full).fetchone()[0]


def snapshot(url: str, out_dir: Path, workers: int = 4) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    todo = calls()
    log.info("%d llamadas", len(todo))
    files: dict[str, dict] = {}
    t0 = time.time()
    with ThreadPoolExecutor(workers) as pool:
        results = pool.map(lambda c: _run(url, c[1], c[2]), todo)
        for i, ((file, _fn, args), res) in enumerate(zip(todo, results), 1):
            files.setdefault(file, {})[key(args)] = res
            if i % 500 == 0:
                log.info("%d/%d (%.0f s)", i, len(todo), time.time() - t0)

    # Detalle de cada mes de Playlists (los meses salen de api_playlist_months)
    with connect(url) as c:
        T = DEMO_TODAY.isoformat()
        months = files["api_playlist_months"][key({"p_today": T})] or []
        det = {}
        for m in months:
            args = {"p_month": m["month"], "p_today": T}
            det[key(args)] = c.execute("select public.api_monthly_obsession(%(p_month)s, %(p_today)s)", args).fetchone()[0]
        files["api_monthly_obsession"] = det
        meta = _meta(c)

    total = 0
    for file, data in sorted(files.items()):
        raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
        gz = gzip.compress(raw, compresslevel=9, mtime=0)
        (out_dir / f"{file}.json.gz").write_bytes(gz)
        total += len(gz)
        log.info("%-34s %6d respuestas %8.1f KB → %7.1f KB", file, len(data), len(raw) / 1024, len(gz) / 1024)
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log.info("Total comprimido: %.1f MB en %d ficheros (%.0f s)", total / 1048576, len(files), time.time() - t0)


def _meta(c: psycopg.Connection) -> dict:
    """Datos fijos de la demo: «hoy», el rango y la última escucha («Ahora suena»)."""
    last = c.execute(
        """
        select t.name, a.name, al.name, coalesce(al.cover_url_md, al.cover_url, al.cover_url_sm), f.played_at_utc
          from fact_scrobble f
          join dim_track t using (track_key)
          join dim_artist a on a.artist_key = t.artist_key
          left join dim_album al using (album_key)
         order by f.played_at_utc desc limit 1
        """).fetchone()
    return {
        "today": DEMO_TODAY.isoformat(),
        "first_day": FIRST_DAY.isoformat(),
        "last_scrobble_at": last[4].isoformat() if last else None,
        "now_playing": {"nowPlaying": False, "track": last[0], "artist": last[1], "album": last[2],
                        "image": last[3], "playedAt": last[4].isoformat()} if last else None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m sona_ingest.demo", description=__doc__.split("\n")[0])
    parser.add_argument("command", choices=["build", "snapshot"])
    parser.add_argument("--target", required=True, help="URL del Postgres desechable de la demo")
    parser.add_argument("--out", default="demo-data", help="snapshot: carpeta de salida")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S")
    if args.command == "build":
        build(os.environ["SUPABASE_DB_URL"], args.target)
    else:
        snapshot(args.target, Path(args.out), args.workers)
    return 0


if __name__ == "__main__":
    sys.exit(main())
