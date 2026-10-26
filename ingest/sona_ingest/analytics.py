"""Capa analítica (Fase 3): mantenimiento y comprobaciones.

* ``compute_album_groups``: rellena dim_album.album_group (ediciones de un
  mismo disco juntas; recopilatorios de Spotify por su ID de álbum).
* ``refresh``: refresca las vistas materializadas de ``analytics`` en orden
  de dependencia. Se llama al final de cada ingesta (cron) y a mano con
  ``python -m sona_ingest refresh-analytics``.
* ``bench``: mide cuánto tarda cada función con datos reales (objetivo:
  < 300 ms) y valida los tops de semanas cerradas contra los charts
  semanales de Last.fm. Escribe docs/informes/fase3.md.
"""

from __future__ import annotations

import logging
import statistics
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg

from .db import ANALYTICS_LOCK_ID, set_state
from .lastfm import LastfmClient
from .normalize import norm_album_group

log = logging.getLogger(__name__)

# Orden de refresco: cada vista depende de las anteriores.
MATERIALIZED_VIEWS = [
    "mv_track_minutes",
    "mv_scrobble",
    "mv_daily_track",
    "mv_daily_artist",
    "mv_daily_album",
    "mv_daily_hour",
    "mv_first_play",
    "mv_daily_macro",
    "mv_artist_info",
    "mv_album_info",
    "mv_track_info",
    # Fase 5 · Obsesión (dependen de las diarias y de mv_first_play)
    "mv_obsession_week",
    "mv_obsession_typical",
    "mv_loop_records",
    # Fase 5 · Descubrir (y Viaje en el tiempo)
    "mv_artist_year",
    "mv_daily_mainstream",
    # Fase 5 · Viaje en el tiempo (mv_eras usa casi todas las anteriores)
    "mv_release_year",
    "mv_year_summary",
    "mv_eras",
    # Fase 5 · Géneros
    "mv_artist_micro",
    "mv_daily_franja_macro",
]

TARGET_MS = 300


def album_group_key(artist_key: int, name: str, album_type: str | None, spotify_album_id: str | None) -> str:
    """Clave de agrupación de un álbum."""
    if album_type == "compilation" and spotify_album_id:
        return f"sp:{spotify_album_id}"            # recopilatorio: "Varios artistas"
    return f"a{artist_key}:{norm_album_group(name)}"


def compute_album_groups(conn: psycopg.Connection) -> int:
    """Recalcula dim_album.album_group donde haya cambiado. Devuelve cuántas filas."""
    rows = conn.execute("select album_key, artist_key, name, album_type, spotify_album_id, album_group from dim_album").fetchall()
    updates = []
    for album_key, artist_key, name, album_type, spotify_album_id, current in rows:
        key = album_group_key(artist_key, name, album_type, spotify_album_id)
        if key != current:
            updates.append((key, album_key))
    if updates:
        with conn.transaction(), conn.cursor() as cur:
            cur.executemany("update dim_album set album_group = %s where album_key = %s", updates)
    return len(updates)


def refresh(conn: psycopg.Connection) -> float:
    """Recalcula grupos de álbum y refresca todas las vistas. Devuelve segundos."""
    # El enriquecimiento y la ingesta tienen relojes independientes. Serializar
    # TODOS los refrescos evita mezclar versiones de las vistas entre ambos.
    conn.execute("select pg_advisory_lock(%s)", (ANALYTICS_LOCK_ID,))
    try:
        return _refresh_locked(conn)
    finally:
        conn.execute("select pg_advisory_unlock(%s)", (ANALYTICS_LOCK_ID,))


def _refresh_locked(conn: psycopg.Connection) -> float:
    start = time.monotonic()
    # Marca de los datos al empezar, no al acabar: una ingesta que llegue
    # durante el refresco debe provocar otro en la siguiente sincronización.
    loaded_at = conn.execute("select max(loaded_at) from fact_scrobble").fetchone()[0]
    changed = compute_album_groups(conn)
    if changed:
        log.info("Grupos de álbum actualizados: %d", changed)
    for mv in MATERIALIZED_VIEWS:
        populated = conn.execute(
            "select ispopulated from pg_matviews where schemaname = 'analytics' and matviewname = %s", (mv,)
        ).fetchone()[0]
        # CONCURRENTLY no bloquea las lecturas de la web, pero exige que la vista ya tenga datos.
        conn.execute(f"refresh materialized view {'concurrently ' if populated else ''}analytics.{mv}")
    elapsed = time.monotonic() - start
    # Para el "actualizado hace X" de la web
    set_state(conn, "analytics_refreshed_at", {
        "at": datetime.now(UTC).isoformat(), "seconds": round(elapsed, 1),
        "source_loaded_at": loaded_at.isoformat() if loaded_at else None,
    })
    log.info("Analítica refrescada en %.1f s.", elapsed)
    return elapsed


# ---------------------------------------------------------------------
# Banco de pruebas e informe
# ---------------------------------------------------------------------

def _timed(conn: psycopg.Connection, sql: str, params: tuple, runs: int = 5) -> tuple[float, int]:
    """Mediana de ``runs`` ejecuciones, en ms, y nº de filas."""
    times, n = [], 0
    for _ in range(runs):
        t0 = time.perf_counter()
        n = len(conn.execute(sql, params).fetchall())
        times.append((time.perf_counter() - t0) * 1000)
    return statistics.median(times), n


def bench(conn: psycopg.Connection, lastfm: LastfmClient | None, path: Path) -> list[tuple[str, float, int]]:
    today = conn.execute("select (now() at time zone 'Europe/Madrid')::date").fetchone()[0]
    y_ago = today - timedelta(days=364)
    d90 = today - timedelta(days=89)
    cases = [
        ("kpis · semana en curso", "select * from analytics.kpis('week', %s)", (today,)),
        ("kpis · día en curso", "select * from analytics.kpis('day', %s)", (today,)),
        ("kpis · año en curso", "select * from analytics.kpis('year', %s)", (today,)),
        ("series · semana", "select * from analytics.series('week', %s)", (today,)),
        ("series · año", "select * from analytics.series('year', %s)", (today,)),
        ("top artistas · semana (10)", "select * from analytics.top('artist', 'week', %s, 10)", (today,)),
        ("top álbumes · mes (10)", "select * from analytics.top('album', 'month', %s, 10)", (today,)),
        ("top pistas · año (10)", "select * from analytics.top('track', 'year', %s, 10)", (today,)),
        ("top artistas · año (11–50)", "select * from analytics.top('artist', 'year', %s, 40, 10)", (today,)),
        ("top_insights artistas · semana", "select * from analytics.top_insights('artist', 'week', %s)", (today,)),
        ("top_insights pistas · mes", "select * from analytics.top_insights('track', 'month', %s)", (today,)),
        ("clock · 90 días", "select * from analytics.clock(%s, %s)", (d90, today)),
        ("clock · 90 días laborables", "select * from analytics.clock(%s, %s, 'laborables')", (d90, today)),
        ("franjas · 90 días", "select * from analytics.franjas(%s, %s)", (d90, today)),
        ("obsession", "select * from analytics.obsession(%s)", (today,)),
        ("streaks", "select * from analytics.streaks()", ()),
        ("calendar · 12 meses", "select * from analytics.calendar(%s, %s)", (y_ago, today)),
        ("macro_series · semanal, 12 meses", "select * from analytics.macro_series('week', %s, %s)", (y_ago, today)),
        ("macro_series · mensual, todo", "select * from analytics.macro_series('month', %s, %s)",
         (today.replace(year=2017, month=1, day=1), today)),
    ]
    results = []
    for label, sql, params in cases:
        ms, n = _timed(conn, sql, params)
        results.append((label, ms, n))
        log.info("  %-36s %7.1f ms  (%d filas)", label, ms, n)

    validation = _validate_with_lastfm(conn, lastfm) if lastfm else []
    _write_report(conn, path, results, validation)
    return results


def _validate_with_lastfm(conn: psycopg.Connection, lastfm: LastfmClient, weeks: int = 3) -> list[dict]:
    """Compara nuestros recuentos por artista con user.getWeeklyArtistChart de
    Last.fm en sus propias semanas (rangos UTC que publica Last.fm)."""
    charts = lastfm._request("user.getWeeklyChartList", user=lastfm.user)["weeklychartlist"]["chart"]
    out = []
    for c in charts[-weeks:]:
        f, t = int(c["from"]), int(c["to"])
        data = lastfm._request("user.getWeeklyArtistChart", user=lastfm.user, **{"from": f, "to": t})
        theirs = {a["name"]: int(a["playcount"]) for a in data["weeklyartistchart"].get("artist", [])[:10]}
        ours = dict(conn.execute(
            """
            select ai.name, sum(a.plays)::int
              from analytics._agg('artist', to_timestamp(%s), to_timestamp(%s)) a
              join analytics.mv_artist_info ai on ai.artist_key::text = a.key
             group by ai.name
            """,
            (f, t),
        ).fetchall())
        diffs = {name: (n, ours.get(name, 0)) for name, n in theirs.items() if ours.get(name, 0) != n}
        out.append({"from": datetime.fromtimestamp(f, UTC), "to": datetime.fromtimestamp(t, UTC),
                    "checked": len(theirs), "diffs": diffs})
    return out


def _write_report(conn, path: Path, results, validation) -> None:
    sizes = conn.execute(
        """
        select c.relname, pg_size_pretty(pg_total_relation_size(c.oid))
          from pg_class c join pg_namespace n on n.oid = c.relnamespace
         where n.nspname = 'analytics' and c.relkind in ('m', 'r')
         order by pg_total_relation_size(c.oid) desc
        """).fetchall()
    total = conn.execute(
        "select pg_size_pretty(sum(pg_total_relation_size(c.oid))) from pg_class c "
        "join pg_namespace n on n.oid = c.relnamespace where n.nspname = 'analytics' and c.relkind in ('m', 'r')"
    ).fetchone()[0]
    db = conn.execute("select pg_size_pretty(pg_database_size(current_database()))").fetchone()[0]
    est = conn.execute(
        "select round(100.0 * sum(minutes_est) / nullif(sum(minutes), 0), 1) from analytics.mv_daily_track").fetchone()[0]
    lines = [
        "# Fase 3 · Capa analítica: rendimiento y validación",
        "",
        f"Generado por `python -m sona_ingest bench-analytics` el {datetime.now(UTC):%d/%m/%Y %H:%M} UTC, "
        "contra la base real. Cada tiempo es la mediana de 5 ejecuciones desde el PC local (incluye la red hasta Supabase).",
        "",
        f"## Tiempos (objetivo < {TARGET_MS} ms)",
        "",
        "| Consulta | ms | Filas | |",
        "|---|---:|---:|:---:|",
    ]
    for label, ms, n in results:
        lines.append(f"| {label} | {ms:.0f} | {n} | {'✅' if ms < TARGET_MS else '⚠️'} |")
    lines += [
        "",
        "## Tamaño",
        "",
        f"Esquema `analytics`: **{total}** (base de datos completa: {db}). "
        f"Minutos estimados (sin duración de Spotify todavía): {est} % del total.",
        "",
        "| Objeto | Tamaño |",
        "|---|---:|",
    ] + [f"| {n} | {s} |" for n, s in sizes]
    if validation:
        lines += [
            "",
            "## Validación contra Last.fm (charts semanales)",
            "",
            "Escuchas de los 10 primeros artistas de `user.getWeeklyArtistChart` frente a las nuestras en el mismo rango UTC.",
            "",
            "| Semana (UTC) | Artistas comparados | Diferencias |",
            "|---|---:|---|",
        ]
        for v in validation:
            diffs = "ninguna" if not v["diffs"] else "; ".join(
                f"{k}: Last.fm {a} / Sona {b}" for k, (a, b) in v["diffs"].items())
            lines.append(f"| {v['from']:%d/%m %H:%M} – {v['to']:%d/%m %H:%M} | {v['checked']} | {diffs} |")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
