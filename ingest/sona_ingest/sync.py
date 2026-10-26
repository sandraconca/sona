"""Sincronización frecuente: Last.fm y estadísticas, sin depender de Spotify."""

import logging
from datetime import UTC, datetime

import psycopg

from .analytics import refresh
from .db import get_state, ingest_lock, set_state
from .jobs import BACKFILL_KEY, run_incremental
from .lastfm import LastfmClient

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


def run_sync(conn: psycopg.Connection, client: LastfmClient) -> dict:
    """Reutiliza la carga idempotente y publica solo tras completar la analítica.

    Si falla el refresco después de guardar las escuchas, la marca loaded_at
    obliga a reintentarlo aunque la siguiente carga no encuentre filas nuevas.
    Una ejecución sin escuchas nuevas comprueba Last.fm sin rehacer 21 vistas.
    """
    with ingest_lock(conn) as got:
        if not got:
            return {"status": "busy"}
        if not (get_state(conn, BACKFILL_KEY) or {}).get("completed_at"):
            raise RuntimeError("El backfill debe completarse antes de activar el cron.")

        inserted = run_incremental(conn, client)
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
