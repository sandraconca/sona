"""Endpoint privado de playlists (POST /api/playlist).

Lo llama pg_net desde ``api_playlist_request`` (función de la base que ya ha
comprobado que pide la propietaria) con el mismo secreto que el cron. Solo
atiende peticiones que existen en ``playlist_job`` y siguen en cola.
"""

import hmac
import json
import logging
import os

from .config import db_url
from .db import connect
from .playlists import run_job, spotify_from_server

log = logging.getLogger(__name__)


def handle_playlist(authorization: str | None, body: bytes) -> tuple[int, dict]:
    secret = os.environ.get("CRON_SECRET", "")
    if not secret:
        return 503, {"error": "Servicio no configurado"}
    if not hmac.compare_digest((authorization or "").encode(), f"Bearer {secret}".encode()):
        return 401, {"error": "No autorizado"}
    try:
        job_id = int(json.loads(body or b"{}")["job_id"])
    except (ValueError, KeyError, TypeError):
        return 400, {"error": "Falta job_id"}
    try:
        with connect(db_url()) as conn:
            conn.execute("set statement_timeout = '60s'")
            return 200, run_job(conn, job_id, spotify_from_server)
    except Exception as exc:   # sin detalles: pueden contener la URL de la base
        log.error("Playlist fallida (%s)", type(exc).__name__)
        return 503, {"error": "No se ha podido atender la petición"}
