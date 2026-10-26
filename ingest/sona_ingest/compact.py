"""Compactación MANUAL de vistas de analytics (procedimiento en docs/compactacion.md).

No se programa: solo se ejecuta a mano cuando el mantenimiento semanal avisa
de hinchazón significativa (decisión del 26/10/2026).

* Sin ``--apply`` (por defecto) solo ESTIMA: copia cada vista a una tabla
  temporal con los mismos índices, mide su tamaño compacto y deshace (ROLLBACK).
  No toca las vistas.
* Con ``--apply``:
  1. exige ``--backup-checked`` (copia reciente comprobada, paso manual);
  2. toma los bloqueos de ingesta y de analítica (los refrescos de Vercel,
     GitHub y la CLI esperan) y pausa el cron ``sona-sync`` si existe;
  3. ``VACUUM (FULL, ANALYZE)`` vista a vista, con ``lock_timeout`` para no
     encolar las consultas de la web; copia las mismas filas sin recalcular;
  4. comprueba filas y suma de comprobación antes/después y guarda la nueva
     referencia compacta para la vigilancia semanal;
  5. en un ``finally``, reactiva el cron y libera los bloqueos aunque falle algo.
"""

from __future__ import annotations

import logging
import time

import psycopg

from .db import ANALYTICS_LOCK_ID, INGEST_LOCK_ID
from .maintenance import MB, record_baseline

log = logging.getLogger(__name__)

# Merece la pena compactar una vista si se recuperan ≥ 2 MB y ≥ 20 % de su tamaño
MIN_GAIN = 2 * MB
MIN_GAIN_RATIO = 0.20
CRON_JOB = "sona-sync"


def _size(conn: psycopg.Connection, rel: str) -> int:
    return conn.execute("select pg_total_relation_size(%s::regclass)", (rel,)).fetchone()[0]


def estimate(conn: psycopg.Connection, views: list[str]) -> list[dict]:
    """Tamaño actual y compacto de cada vista (copia temporal + mismos índices; ROLLBACK)."""
    out = []
    with conn.transaction(force_rollback=True):
        for v in views:
            now = _size(conn, f"analytics.{v}")
            conn.execute(f"create temp table tmp_{v} as table analytics.{v}")
            for (d,) in conn.execute("select pg_get_indexdef(indexrelid) from pg_index where indrelid = %s::regclass",
                                     (f"analytics.{v}",)).fetchall():
                conn.execute(f"create index on tmp_{v} using {d.split(' USING ', 1)[1]}")
            compact = _size(conn, f"tmp_{v}")
            gain = now - compact
            out.append({"view": v, "now": now, "compact": compact, "gain": gain,
                        "worth": gain >= MIN_GAIN and gain >= MIN_GAIN_RATIO * now})
    return out


def _fingerprint(conn: psycopg.Connection, v: str) -> tuple[int, str]:
    """Filas y suma (independiente del orden) de un hash de cada fila."""
    n, h = conn.execute(
        f"select count(*), coalesce(sum(hashtextextended(t::text, 0)), 0)::text from analytics.{v} t").fetchone()
    return n, h


def _cron_exists(conn: psycopg.Connection) -> bool:
    return conn.execute("select to_regclass('cron.job') is not null").fetchone()[0] and \
        conn.execute("select exists (select 1 from cron.job where jobname = %s)", (CRON_JOB,)).fetchone()[0]


def _set_cron(conn: psycopg.Connection, active: bool) -> None:
    conn.execute("select cron.alter_job((select jobid from cron.job where jobname = %s), active := %s)",
                 (CRON_JOB, active))


def apply(conn: psycopg.Connection, views: list[str], lock_timeout_s: int = 10) -> dict:
    """Compacta las vistas indicadas. La conexión debe estar en autocommit (VACUUM)."""
    result = {"views": [], "db_before": None, "db_after": None, "seconds": None}
    start = time.monotonic()
    got = conn.execute("select pg_try_advisory_lock(%s), pg_try_advisory_lock(%s)",
                       (ANALYTICS_LOCK_ID, INGEST_LOCK_ID)).fetchone()
    if not all(got):
        conn.execute("select pg_advisory_unlock_all()")
        raise RuntimeError("Hay una ingesta o un refresco en marcha: no se toca nada. Prueba en unos minutos.")
    cron = _cron_exists(conn)
    paused = False
    try:
        if cron:
            _set_cron(conn, False)
            paused = True
            log.info("Cron %s en pausa.", CRON_JOB)
        result["db_before"] = conn.execute("select pg_database_size(current_database())").fetchone()[0]
        conn.execute(f"set lock_timeout = '{int(lock_timeout_s)}s'")
        for v in views:
            before = _size(conn, f"analytics.{v}")
            fp = _fingerprint(conn, v)
            for attempt in range(1, 4):
                t0 = time.monotonic()
                try:
                    conn.execute(f"vacuum (full, analyze) analytics.{v}")
                    break
                except psycopg.errors.LockNotAvailable:
                    log.warning("%s ocupada por una consulta (intento %d); reintento en 5 s.", v, attempt)
                    time.sleep(5)
            else:
                raise RuntimeError(f"No se pudo bloquear {v} tras 3 intentos.")
            secs = time.monotonic() - t0
            if _fingerprint(conn, v) != fp:
                raise RuntimeError(f"¡{v} ha cambiado de contenido al compactarla!")
            after = _size(conn, f"analytics.{v}")
            result["views"].append({"view": v, "before": before, "after": after, "seconds": round(secs, 1)})
            log.info("  %-24s %6.1f → %6.1f MB en %.1f s (mismas filas)", v, before / MB, after / MB, secs)
        conn.execute("reset lock_timeout")
        record_baseline(conn, only=views)
        result["db_after"] = conn.execute("select pg_database_size(current_database())").fetchone()[0]
    finally:
        try:
            if paused:
                _set_cron(conn, True)
                log.info("Cron %s reactivado.", CRON_JOB)
        finally:
            conn.execute("select pg_advisory_unlock_all()")
            result["seconds"] = round(time.monotonic() - start, 1)
    return result
