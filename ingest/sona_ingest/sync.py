"""Sincronización frecuente: escuchas (Spotify o Last.fm) y estadísticas."""

import logging
from collections.abc import Callable
from datetime import UTC, datetime

import psycopg

from .analytics import refresh
from .db import get_state, ingest_lock, set_state
from .jobs import BACKFILL_KEY, run_incremental
from .spotify_listens import SOURCE_KEY, run_spotify_incremental, spotify_client

log = logging.getLogger(__name__)


def freeze_months(conn: psycopg.Connection) -> int:
    """Congela las «Obsesiones mensuales» de los meses que cumplen 72 h cerrados.

    Es barato (solo mira los meses aún sin congelar) y nunca debe tumbar la
    sincronización: si falla, se registra y se reintenta en el siguiente ciclo.
    """
    try:
        n = conn.execute("select analytics.freeze_monthly_obsessions(now())").fetchone()[0]
        if n:
            log.info("Obsesiones mensuales congeladas: %d mes(es).", n)
        return n
    except psycopg.Error as exc:
        log.error("No se pudieron congelar las obsesiones mensuales (%s).", type(exc).__name__)
        return 0


def run_sync(conn: psycopg.Connection, lastfm_client: Callable) -> dict:
    """Reutiliza la carga idempotente y publica solo tras completar la analítica.

    Si falla el refresco después de guardar las escuchas, la marca loaded_at
    obliga a reintentarlo aunque la siguiente carga no encuentre filas nuevas.
    Una ejecución sin escuchas nuevas no rehace las 21 vistas.

    La fuente la decide ``ingest_state.listen_source`` (Last.fm si no existe).
    ``lastfm_client`` crea su cliente solo si hace falta: con Spotify como fuente
    no se necesitan las claves de Last.fm.
    """
    with ingest_lock(conn) as got:
        if not got:
            return {"status": "busy"}
        if not (get_state(conn, BACKFILL_KEY) or {}).get("completed_at"):
            raise RuntimeError("El backfill debe completarse antes de activar el cron.")

        if (get_state(conn, SOURCE_KEY) or {}).get("source") == "spotify":
            inserted = run_spotify_incremental(conn, spotify_client)
        else:
            inserted = run_incremental(conn, lastfm_client())
        state = get_state(conn, "analytics_refreshed_at") or {}
        loaded_at = conn.execute("select max(loaded_at) from fact_scrobble").fetchone()[0]
        published = state.get("source_loaded_at")
        needs_refresh = (
            inserted > 0 or not state.get("at") or "source_loaded_at" not in state
            or (loaded_at is not None and
                (published is None or loaded_at > datetime.fromisoformat(published)))
        )
        if needs_refresh:
            refresh(conn)
        freeze_months(conn)

        at = datetime.now(UTC).isoformat()
        set_state(conn, "sync_succeeded_at", {"at": at})
        return {"status": "ok", "inserted": inserted, "refreshed": bool(needs_refresh), "checked_at": at}
