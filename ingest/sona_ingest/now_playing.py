"""«Ahora suena» desde Spotify (09/12/2026).

Last.fm ya no deja leer (exige Pro), y la web no tiene claves de Spotify. El
camino es el mismo que el de las playlists:

1. La web llama a ``api_now_playing()`` (base de datos). Si la última consulta
   tiene más de 60 s, la función pide al servicio de ingesta, con pg_net y en
   segundo plano, que la actualice; y devuelve lo que ya hay guardado.
2. El servicio (POST /api/now-playing) llama aquí: pregunta a Spotify qué suena
   (``GET /me/player/currently-playing``) y lo guarda en
   ``ingest_state.now_playing``. La web lo ve en su siguiente consulta (30 s).

Cuota: Spotify corta hacia las 600 GET cada 24 h, compartidas con el
enriquecimiento y las escuchas. «Ahora suena» tiene su propio máximo de 150 al
día (``NOW_PLAYING_DAILY_LIMIT``) y además los descuenta del presupuesto común
de GET, dentro de la reserva (``enrich.GET_RESERVE``): así nunca deja sin cuota
a las escuchas ni al enriquecimiento. Agotado el máximo, la web muestra la
última escucha hasta que se abra la ventana siguiente.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import psycopg

from .db import get_state, set_state

log = logging.getLogger(__name__)

STATE_KEY = "now_playing"
BUDGET_KEY = "spotify_now_playing"
NOW_PLAYING_DAILY_LIMIT = 150
SCOPE = "user-read-currently-playing"
PATH = "/me/player/currently-playing"


def parse_current(payload: dict[str, Any] | None) -> dict[str, Any] | None:
    """La canción de la respuesta de Spotify, o None si no suena nada (o es un
    pódcast o un anuncio, que no tienen canción)."""
    item = (payload or {}).get("item") or {}
    if (payload or {}).get("currently_playing_type", "track") != "track" or item.get("type") != "track":
        return None
    from .spotify import _image_sizes
    album = item.get("album") or {}
    _, medium, small = _image_sizes(album.get("images"))
    artists = [a.get("name") for a in item.get("artists") or [] if a.get("name")]
    if not item.get("name") or not artists:
        return None
    return {"spotify_id": item.get("id"), "track": item["name"], "artist": artists[0],
            "album": album.get("name") or None, "image": medium or small,
            "is_playing": bool(payload.get("is_playing")),
            "progress_ms": payload.get("progress_ms"), "duration_ms": item.get("duration_ms")}


def refresh_now_playing(conn: psycopg.Connection, client_factory: Callable[[psycopg.Connection], Any],
                        now: datetime | None = None) -> dict[str, Any]:
    """Pregunta a Spotify qué suena y lo guarda. Devuelve el estado guardado.

    Nunca lanza por Spotify: un fallo queda en ``status`` y la web muestra la
    última escucha. La última canción vista sonando se conserva (``last``) para
    poder enseñarla como «Última escucha» con su hora exacta.
    """
    from .enrich import (SPOTIFY_PAUSE_KEY, BudgetExhausted, GetBudget, QuotaBudget,
                         spotify_blocked_until)
    from .spotify import SpotifyBlocked

    now = now or datetime.now(UTC)
    prev = get_state(conn, STATE_KEY) or {}
    state: dict[str, Any] = {"checked_at": now.isoformat(), "current": None, "last": prev.get("last")}
    try:
        if get_state(conn, SPOTIFY_PAUSE_KEY) or spotify_blocked_until(conn):
            state["status"] = "spotify_paused"
        else:
            QuotaBudget(conn, BUDGET_KEY, NOW_PLAYING_DAILY_LIMIT, label="«Ahora suena»").consume()
            gets = GetBudget(conn)
            gets.consume(reserved=True)
            try:
                current = parse_current(client_factory(conn).get(PATH))
            except SpotifyBlocked as exc:
                gets.exhaust_until(exc.until)
                raise
            state.update(status="ok", current=current)
            if current and current["is_playing"]:
                state["last"] = dict(current, seen_at=now.isoformat())
    except BudgetExhausted:
        state["status"] = "quota"
    except Exception as exc:   # noqa: BLE001  (solo el tipo: los mensajes pueden llevar URLs)
        state["status"] = f"error: {type(exc).__name__}"
        log.warning("Ahora suena · %s", state["status"])
    set_state(conn, STATE_KEY, state)
    return state
