"""Conexión a Postgres, migraciones, estado y registro de ejecuciones."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from .config import MIGRATIONS_DIR

log = logging.getLogger(__name__)

# Números arbitrarios y fijos para los bloqueos "solo uno a la vez".
# Son independientes: el enriquecimiento (que en local puede durar horas)
# no impide que el cron siga cargando scrobbles.
INGEST_LOCK_ID = 7_301_986          # backfill / incremental
ENRICH_SPOTIFY_LOCK_ID = 7_301_987  # enrich --source spotify
ENRICH_LASTFM_LOCK_ID = 7_301_988   # enrich --source lastfm
ANALYTICS_LOCK_ID = 7_301_989      # refrescos desde Vercel, GitHub y CLI


def connect(url: str) -> psycopg.Connection:
    """Conexión en modo autocommit: cada bloque atómico se marca con
    ``with conn.transaction():`` para que quede claro qué se guarda junto."""
    return psycopg.connect(url, autocommit=True, connect_timeout=20, application_name="sona-ingest")


@contextmanager
def ingest_lock(conn: psycopg.Connection, lock_id: int = INGEST_LOCK_ID) -> Iterator[bool]:
    """Bloqueo de sesión para que backfill e incremental no corran a la vez
    (por ejemplo, el cron de GitHub mientras haces el backfill en tu PC).
    Devuelve False si otra ejecución ya lo tiene."""
    got = conn.execute("select pg_try_advisory_lock(%s)", (lock_id,)).fetchone()[0]
    try:
        yield got
    finally:
        if got:
            conn.execute("select pg_advisory_unlock(%s)", (lock_id,))


# ---------------------------------------------------------------------
# Migraciones
# ---------------------------------------------------------------------

def migrate(conn: psycopg.Connection, migrations_dir: Path = MIGRATIONS_DIR) -> list[str]:
    """Aplica, en orden, los .sql de supabase/migrations que aún no se han aplicado.

    Cada fichero va en su propia transacción: si falla, no queda a medias.
    Las aplicadas se apuntan en la tabla ``schema_migrations``.
    """
    with conn.transaction():
        conn.execute(
            """
            create table if not exists schema_migrations (
                version     text primary key,
                applied_at  timestamptz not null default now()
            );
            alter table schema_migrations enable row level security;
            """
        )
    applied = {r[0] for r in conn.execute("select version from schema_migrations")}

    done = []
    for path in sorted(migrations_dir.glob("*.sql")):
        version = path.stem
        if version in applied:
            continue
        log.info("Aplicando migración %s …", path.name)
        with conn.transaction():
            conn.execute(path.read_text(encoding="utf-8"))
            conn.execute("insert into schema_migrations (version) values (%s)", (version,))
        done.append(version)
    return done


# ---------------------------------------------------------------------
# Estado (clave → valor JSON)
# ---------------------------------------------------------------------

def get_state(conn: psycopg.Connection, key: str) -> dict[str, Any] | None:
    row = conn.execute("select value from ingest_state where key = %s", (key,)).fetchone()
    return row[0] if row else None


def set_state(conn: psycopg.Connection, key: str, value: dict[str, Any]) -> None:
    conn.execute(
        """
        insert into ingest_state (key, value) values (%s, %s)
        on conflict (key) do update set value = excluded.value, updated_at = now()
        """,
        (key, Jsonb(value)),
    )


# ---------------------------------------------------------------------
# Registro de ejecuciones (tabla ingest_run)
# ---------------------------------------------------------------------

def start_run(conn: psycopg.Connection, kind: str, range_from: datetime | None, range_to: datetime | None) -> int:
    return conn.execute(
        "insert into ingest_run (kind, range_from, range_to) values (%s, %s, %s) returning run_id",
        (kind, range_from, range_to),
    ).fetchone()[0]


def finish_run(
    conn: psycopg.Connection, run_id: int, status: str, read: int, inserted: int, error: str | None = None
) -> None:
    conn.execute(
        """
        update ingest_run
           set status = %s, finished_at = now(),
               scrobbles_read = %s, scrobbles_inserted = %s, error = %s
         where run_id = %s
        """,
        (status, read, inserted, error, run_id),
    )
