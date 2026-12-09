"""Endpoint privado de «Ahora suena» (POST /api/now-playing).

Lo llama pg_net desde ``api_now_playing`` (función de la base que ya ha
comprobado que pide la propietaria y que limita a una consulta por minuto),
con el mismo secreto que el cron. No devuelve la canción: la deja en
``ingest_state.now_playing`` y la web la lee de la base.
"""

import hmac
import logging
import os

from .config import db_url
from .db import connect
from .now_playing import SCOPE, refresh_now_playing
from .playlists import spotify_from_server

log = logging.getLogger(__name__)


def handle_now_playing(authorization: str | None) -> tuple[int, dict]:
    secret = os.environ.get("CRON_SECRET", "")
    if not secret:
        return 503, {"error": "Servicio no configurado"}
    if not hmac.compare_digest((authorization or "").encode(), f"Bearer {secret}".encode()):
        return 401, {"error": "No autorizado"}
    try:
        with connect(db_url()) as conn:
            conn.execute("set statement_timeout = '20s'")
            state = refresh_now_playing(conn, lambda c: spotify_from_server(c, SCOPE))
        return 200, {"status": state["status"]}
    except Exception as exc:   # sin detalles: pueden contener la URL de la base
        log.error("Ahora suena fallido (%s)", type(exc).__name__)
        return 503, {"error": "No se ha podido atender la petición"}
