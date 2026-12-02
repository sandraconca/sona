"""Endpoint privado del cron. Las credenciales solo existen en el servidor."""

import hmac
import logging
import os

from .config import db_url, require
from .db import connect
from .lastfm import LastfmClient
from .sync import run_sync

log = logging.getLogger(__name__)


def handle_sync(authorization: str | None) -> tuple[int, dict]:
    secret = os.environ.get("CRON_SECRET", "")
    if not secret:
        return 503, {"error": "Sincronización no configurada"}
    if not hmac.compare_digest((authorization or "").encode(), f"Bearer {secret}".encode()):
        return 401, {"error": "No autorizado"}

    try:
        def lastfm_client() -> LastfmClient:
            # Reintentos cortos: el cron volverá a intentar el rango pendiente.
            # No se avanza el punto de carga hasta haber obtenido todas las páginas.
            env = require("LASTFM_API_KEY", "LASTFM_USER")
            return LastfmClient(env["LASTFM_API_KEY"], env["LASTFM_USER"],
                                timeout=10, max_retries=2, deadline_seconds=100)

        with connect(db_url()) as conn:
            conn.execute("set statement_timeout = '80s'")
            conn.execute("set lock_timeout = '10s'")
            result = run_sync(conn, lastfm_client)
        return (409 if result["status"] == "busy" else 200), result
    except (Exception, SystemExit) as exc:
        # Las excepciones de conexión pueden contener la URL o la API key.
        # El detalle de las cargas queda en ingest_run; HTTP nunca lo devuelve.
        log.error("Sincronización fallida (%s)", type(exc).__name__)
        return 503, {"error": "No se ha podido completar la sincronización"}
