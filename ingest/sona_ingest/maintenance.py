"""Mantenimiento semanal (lo ejecuta el workflow de backup).

1. VACUUM (ANALYZE) de las vistas materializadas de ``analytics``: los
   REFRESH CONCURRENTLY reescriben filas y dejan filas muertas; el
   autovacuum las limpia, pero una pasada semanal lo garantiza (es barata).
2. Registra el tamaño de la base, los 10 objetos más grandes y las filas
   muertas en ``db_size_log``.
3. Devuelve si se supera el umbral (400 MB, el plan gratuito da 500): el
   comando termina con error para que GitHub envíe el aviso.
"""

from __future__ import annotations

import logging

import psycopg
from psycopg.types.json import Jsonb

log = logging.getLogger(__name__)

SIZE_LIMIT_BYTES = 400 * 1024 * 1024


def run_maintenance(conn: psycopg.Connection, limit_bytes: int = SIZE_LIMIT_BYTES) -> tuple[int, bool]:
    """Devuelve (bytes de la base, ¿supera el umbral?)."""
    mvs = [r[0] for r in conn.execute(
        "select matviewname from pg_matviews where schemaname = 'analytics' order by 1").fetchall()]
    for mv in mvs:
        conn.execute(f"vacuum (analyze) analytics.{mv}")   # VACUUM no admite transacción: conexión en autocommit
    log.info("VACUUM (ANALYZE) de %d vistas de analytics.", len(mvs))

    db_bytes = conn.execute("select pg_database_size(current_database())").fetchone()[0]
    largest = [{"objeto": n, "bytes": b} for n, b in conn.execute(
        """
        select n.nspname || '.' || c.relname, pg_total_relation_size(c.oid)
          from pg_class c join pg_namespace n on n.oid = c.relnamespace
         where c.relkind in ('r', 'm') and n.nspname in ('public', 'analytics')
         order by 2 desc limit 10
        """).fetchall()]
    dead = {n: d for n, d in conn.execute(
        "select relname, n_dead_tup from pg_stat_user_tables where schemaname = 'analytics' order by 1").fetchall()}
    conn.execute("insert into db_size_log (db_bytes, largest, dead_tuples) values (%s, %s, %s)",
                 (db_bytes, Jsonb(largest), Jsonb(dead)))

    over = db_bytes > limit_bytes
    log.info("Tamaño de la base: %.0f MB (umbral %.0f MB).", db_bytes / 1048576, limit_bytes / 1048576)
    for item in largest:
        log.info("  %-40s %6.1f MB", item["objeto"], item["bytes"] / 1048576)
    if over:
        log.error("La base supera el umbral de %.0f MB: toca compactar o limpiar.", limit_bytes / 1048576)
    return db_bytes, over
