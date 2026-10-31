"""Obtiene el refresh token de Spotify (se ejecuta UNA vez, en local).

Flujo "Authorization Code" de OAuth, explicado:
1. Abrimos en tu navegador la página de Spotify que pregunta si autorizas
   a la app "Sona" a leer tu cuenta.
2. Al aceptar, Spotify redirige a http://127.0.0.1:8888/callback con un
   código de un solo uso. Este script levanta un mini servidor web en tu
   propio PC, solo durante unos segundos, para recibir ese código.
3. Cambiamos el código por un "refresh token" y lo escribimos en tu .env y en
   la base (tabla spotify_token, con la fecha de autorización y los permisos
   concedidos). Nunca se muestra por pantalla.

Con ese refresh token, la ingesta pide "access tokens" de 1 hora cada vez
que se ejecuta. CADUCA A LOS 6 MESES de autorizar (regla de Spotify desde
2026; renovar el access token no lo alarga): la página Playlists avisa 30
días antes y, si caduca, hay que repetir este comando. Si Spotify devuelve un
refresh token nuevo al renovar, se guarda en la base y se usa ese.
"""

from __future__ import annotations

import base64
import logging
import re
import secrets
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import requests

from .config import REPO_ROOT, require

log = logging.getLogger(__name__)

REDIRECT_URI = "http://127.0.0.1:8888/callback"  # debe coincidir EXACTAMENTE con el de la app
AUTHORIZE_URL = "https://accounts.spotify.com/authorize"
TOKEN_URL = "https://accounts.spotify.com/api/token"

# Permisos. El catálogo (buscar pistas, artistas, álbumes) no necesita
# ninguno. Lectura: lo que suena, lo reciente y tus tops. Fase 6 (26/10):
# crear y rellenar playlists PRIVADAS (playlist-modify-private) y leer tus
# playlists privadas (playlist-read-private), para no duplicar una que se
# creó y no se llegó a registrar. 31/10: también playlist-modify-public, para
# poder actualizar una playlist de Sona aunque la hayas hecho pública en
# Spotify (Sona las sigue creando privadas).
SCOPES = ("user-read-currently-playing user-read-recently-played user-top-read "
          "playlist-modify-private playlist-read-private playlist-modify-public")


class _CallbackHandler(BaseHTTPRequestHandler):
    """Atiende la única petición que hace Spotify al redirigir."""

    result: dict[str, str] = {}

    def do_GET(self):  # noqa: N802 (nombre impuesto por http.server)
        parts = urlsplit(self.path)
        if parts.path != "/callback":
            self.send_response(404)
            self.end_headers()
            return
        params = {k: v[0] for k, v in parse_qs(parts.query).items()}
        type(self).result = params
        ok = "code" in params
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        msg = "Listo. Ya puedes cerrar esta pestaña y volver a la terminal." if ok else \
              f"Spotify devolvió un error: {params.get('error', 'desconocido')}. Vuelve a la terminal."
        self.wfile.write(f"<html><body style='font-family:sans-serif;padding:3rem'><h2>Sona</h2><p>{msg}</p></body></html>".encode())

    def log_message(self, *args):  # silencia el log por defecto (incluiría el código)
        pass


def _write_env_value(env_path: Path, name: str, value: str) -> None:
    """Sustituye (o añade) NAME=valor en el .env sin tocar el resto de líneas."""
    text = env_path.read_text(encoding="utf-8-sig") if env_path.exists() else ""
    line = f"{name}={value}"
    pattern = re.compile(rf"^{re.escape(name)}=.*$", re.MULTILINE)
    if pattern.search(text):
        text = pattern.sub(lambda _: line, text, count=1)
    else:
        text = text.rstrip("\n") + f"\n{line}\n"
    env_path.write_text(text, encoding="utf-8")


def run_spotify_auth() -> None:
    env = require("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET")
    state = secrets.token_urlsafe(16)  # protege contra respuestas que no vengan de esta petición
    url = AUTHORIZE_URL + "?" + urlencode({
        "client_id": env["SPOTIFY_CLIENT_ID"],
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "scope": SCOPES,
        "state": state,
        "show_dialog": "true",
    })

    server = HTTPServer(("127.0.0.1", 8888), _CallbackHandler)
    server.timeout = 300  # 5 minutos para que aceptes en el navegador
    log.info("Abriendo el navegador para autorizar Sona en Spotify…")
    log.info("Si no se abre solo, copia esta dirección en el navegador:\n%s", url)
    webbrowser.open(url)
    server.handle_request()
    server.server_close()

    params = _CallbackHandler.result
    if not params:
        raise SystemExit("No llegó respuesta de Spotify en 5 minutos. Vuelve a ejecutar el comando.")
    if params.get("state") != state:
        raise SystemExit("La respuesta no corresponde a esta petición (state distinto). Vuelve a intentarlo.")
    if "code" not in params:
        raise SystemExit(f"Spotify no concedió el acceso: {params.get('error', 'desconocido')}.")

    basic = base64.b64encode(f"{env['SPOTIFY_CLIENT_ID']}:{env['SPOTIFY_CLIENT_SECRET']}".encode()).decode()
    resp = requests.post(
        TOKEN_URL,
        data={"grant_type": "authorization_code", "code": params["code"], "redirect_uri": REDIRECT_URI},
        headers={"Authorization": f"Basic {basic}"},
        timeout=30,
    )
    if resp.status_code != 200:
        # El cuerpo de error de Spotify no contiene secretos (solo error y descripción).
        raise SystemExit(f"Spotify rechazó el intercambio del código ({resp.status_code}): {resp.text[:300]}")
    tokens = resp.json()

    _write_env_value(REPO_ROOT / ".env", "SPOTIFY_REFRESH_TOKEN", tokens["refresh_token"])
    log.info("Refresh token guardado en .env (no se muestra).")

    # También en la base (tabla spotify_token), que es la que manda una vez
    # que existe: así un token nuevo sustituye al que hubiera rotado antes.
    try:
        from .config import db_url
        from .db import connect
        from .enrich import save_refresh_token
        with connect(db_url()) as conn:
            if conn.execute("select to_regclass('spotify_token')").fetchone()[0]:
                save_refresh_token(conn, tokens["refresh_token"])
                # Fecha de autorización (caduca a los 6 meses) y permisos concedidos
                conn.execute("update spotify_token set authorized_at = now(), scopes = %s where id = 1",
                             (tokens.get("scope") or SCOPES,))
                conn.execute("delete from ingest_state where key = 'spotify_auth_error'")
                log.info("Refresh token guardado también en la base (tabla spotify_token), "
                         "con la fecha de autorización y los permisos: %s", tokens.get("scope") or SCOPES)
    except Exception as exc:  # no es crítico: el .env basta
        log.warning("No se pudo guardar el token en la base (%s). Basta con el .env y el secret.", type(exc).__name__)

    # Comprobación: con el access token recién emitido pedimos tu perfil.
    me = requests.get(
        "https://api.spotify.com/v1/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
        timeout=30,
    )
    if me.status_code == 200:
        log.info("Comprobación correcta: la API de Spotify responde con tu cuenta.")
    else:
        log.warning("El token se guardó, pero /v1/me respondió %s: %s", me.status_code, me.text[:300])
