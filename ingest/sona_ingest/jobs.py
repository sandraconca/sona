"""Los trabajos de ingesta: backfill, incremental y comprobación de totales."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import psycopg

from .db import finish_run, get_state, set_state, start_run
from .lastfm import LastfmClient, Scrobble
from .load import load_scrobbles
from .sources import LABELS, LASTFM, current_source

log = logging.getLogger(__name__)

BACKFILL_KEY = "backfill"
INCREMENTAL_KEY = "incremental"

# El incremental vuelve a pedir las últimas 48 h para recoger scrobbles que
# llegan tarde (escuchas sin conexión que el móvil envía después). Son 1–2
# páginas más y los repetidos se descartan solos.
LOOKBACK = timedelta(hours=48)


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat()


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value)


def month_start(dt: datetime) -> datetime:
    return dt.astimezone(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def next_month(dt: datetime) -> datetime:
    return (dt.replace(day=28) + timedelta(days=4)).replace(day=1)


def monthly_windows(start: datetime, until: datetime) -> list[tuple[datetime, datetime]]:
    """Ventanas [inicio, fin) de un mes natural (UTC) entre start y until."""
    windows = []
    cursor = start
    while cursor < until:
        end = min(next_month(month_start(cursor)), until)
        windows.append((cursor, end))
        cursor = end
    return windows


def _fetch_range(client: LastfmClient, start: datetime, end: datetime) -> list[Scrobble]:
    """Todos los scrobbles en [start, end].

    Se pide desde start − 1 s porque no está documentado si ``from`` es
    inclusivo; si algo llega repetido entre ventanas, la clave única lo absorbe.
    """
    scrobbles: list[Scrobble] = []
    for page in client.iter_recent_tracks(int(start.timestamp()) - 1, int(end.timestamp())):
        scrobbles.extend(page.scrobbles)
        if page.total_pages > 1:
            log.debug("  página %d/%d", page.page, page.total_pages)
    return scrobbles


# ---------------------------------------------------------------------
# Backfill
# ---------------------------------------------------------------------

def run_backfill(conn: psycopg.Connection, client: LastfmClient) -> bool:
    """Carga todo el historial, mes a mes y del más antiguo al más reciente.

    Es reanudable: tras guardar cada mes se apunta en ``ingest_state`` hasta
    dónde se ha llegado (en la MISMA transacción que los datos). Si se corta,
    al relanzarlo continúa desde ahí.

    El final del backfill (``until``) se fija en la primera ejecución y no
    cambia al reanudar; lo posterior lo recoge el incremental.

    Devuelve True si el backfill está completo.
    """
    state = get_state(conn, BACKFILL_KEY)

    if state and state.get("completed_at"):
        log.info("El backfill ya se completó el %s. Nada que hacer.", state["completed_at"])
        return True

    if not state:
        log.info("Primera ejecución: buscando la fecha del primer scrobble…")
        info = client.user_info()
        try:
            oldest = client.oldest_scrobble_at()
        except Exception as exc:  # no es crítico: queda la fecha de alta
            log.warning("No se pudo leer el scrobble más antiguo (%s); uso la fecha de alta.", exc)
            oldest = None
        candidates = [d for d in (info.registered_at, oldest) if d is not None]
        if not candidates:
            log.info("La cuenta no tiene scrobbles.")
            candidates = [datetime.now(UTC)]
        state = {
            "start": _iso(month_start(min(candidates))),
            "until": _iso(datetime.now(UTC).replace(microsecond=0)),
            "done_until": None,
            "completed_at": None,
        }
        set_state(conn, BACKFILL_KEY, state)
        log.info("Historial de Last.fm: %s scrobbles desde %s.", f"{info.playcount:,}".replace(",", "."), state["start"][:10])

    until = _parse(state["until"])
    cursor = _parse(state["done_until"] or state["start"])
    windows = monthly_windows(cursor, until)
    if state["done_until"]:
        log.info("Reanudando el backfill desde %s (%d meses pendientes).", cursor.strftime("%Y-%m"), len(windows))
    else:
        log.info("Backfill de %d meses, hasta %s.", len(windows), state["until"][:16])

    run_id = start_run(conn, "backfill", cursor, until)
    read = inserted = 0
    try:
        for i, (start, end) in enumerate(windows, 1):
            scrobbles = _fetch_range(client, start, end)
            with conn.transaction():
                new = load_scrobbles(conn, scrobbles)
                state["done_until"] = _iso(end)
                set_state(conn, BACKFILL_KEY, state)
            read += len(scrobbles)
            inserted += new
            log.info("[%3d/%d] %s · %5d leídos · %5d nuevos", i, len(windows), start.strftime("%Y-%m"), len(scrobbles), new)

        state["completed_at"] = _iso(datetime.now(UTC))
        set_state(conn, BACKFILL_KEY, state)
        finish_run(conn, run_id, "ok", read, inserted)
        log.info("Backfill completo: %d scrobbles leídos, %d nuevos.", read, inserted)
        return True
    except KeyboardInterrupt:
        finish_run(conn, run_id, "interrupted", read, inserted, "interrumpido por la usuaria")
        log.warning("Backfill interrumpido. Vuelve a lanzarlo y seguirá desde donde se quedó.")
        raise
    except Exception as exc:
        finish_run(conn, run_id, "error", read, inserted, str(exc)[:2000])
        log.error("El backfill ha fallado: %s. Lo ya guardado se conserva: relánzalo para continuar.", exc)
        raise


# ---------------------------------------------------------------------
# Incremental
# ---------------------------------------------------------------------

def run_incremental(conn: psycopg.Connection, client: LastfmClient) -> int:
    """Carga lo posterior al último scrobble guardado (menos LOOKBACK).

    Si el backfill no ha terminado, no hace nada y sale sin error: así el
    cron de GitHub puede estar activo desde el principio sin estorbar.
    """
    backfill = get_state(conn, BACKFILL_KEY)
    if not backfill or not backfill.get("completed_at"):
        log.warning("El backfill no está completo todavía: el incremental no hace nada.")
        return 0
    if (source := current_source(conn)) != LASTFM:
        # Last.fm exige Pro para leer (01/12/2026); con Spotify, además, duplicaría
        # (sus horas difieren unos segundos)
        raise RuntimeError(f"La fuente activa es {LABELS[source]}: el incremental de Last.fm está desactivado.")

    last = conn.execute("select max(played_at_utc) from fact_scrobble").fetchone()[0]
    start = (last or _parse(backfill["until"])) - LOOKBACK
    end = datetime.now(UTC).replace(microsecond=0)

    run_id = start_run(conn, "incremental", start, end)
    scrobbles: list[Scrobble] = []
    try:
        scrobbles = _fetch_range(client, start, end)
        with conn.transaction():
            new = load_scrobbles(conn, scrobbles)
            set_state(conn, INCREMENTAL_KEY, {"last_run_at": _iso(end)})
        finish_run(conn, run_id, "ok", len(scrobbles), new)
    except Exception as exc:
        finish_run(conn, run_id, "error", len(scrobbles), 0, str(exc)[:2000])
        raise
    log.info("Incremental desde %s: %d leídos, %d nuevos.", start.strftime("%Y-%m-%d %H:%M"), len(scrobbles), new)
    return new


# ---------------------------------------------------------------------
# Comprobación de totales
# ---------------------------------------------------------------------

@dataclass(frozen=True)
class CountCheck:
    loaded: int
    lastfm_playcount: int

    @property
    def difference(self) -> int:
        return self.lastfm_playcount - self.loaded


def check_counts(conn: psycopg.Connection, client: LastfmClient) -> CountCheck:
    """Compara los scrobbles cargados con el playcount de user.getInfo."""
    loaded = conn.execute("select count(*) from fact_scrobble").fetchone()[0]
    return CountCheck(loaded=loaded, lastfm_playcount=client.user_info().playcount)
