"""De dónde salen las escuchas nuevas: ``ingest_state.listen_source``.

* Sin fila (o ``lastfm``): API de Last.fm. Así fue hasta el 01/12/2026, cuando
  Last.fm empezó a exigir Pro para leer (error 33).
* ``spotify`` (02/12/2026): ``recently-played`` de Spotify (spotify_listens.py).
* ``listenbrainz`` (09/12/2026): ListenBrainz importa los scrobbles de Last.fm
  con su propia clave y Sona los lee de su API pública (listenbrainz.py).
  Spotify sigue capturando como reserva, sin añadir escuchas.

``since`` es el corte: hasta ahí, las escuchas son de la API de Last.fm.
"""

from __future__ import annotations

from datetime import datetime

import psycopg

from .db import get_state

SOURCE_KEY = "listen_source"
LASTFM, SPOTIFY, LISTENBRAINZ = "lastfm", "spotify", "listenbrainz"
LABELS = {LASTFM: "Last.fm", SPOTIFY: "Spotify", LISTENBRAINZ: "ListenBrainz"}


def source_state(conn: psycopg.Connection) -> dict:
    return get_state(conn, SOURCE_KEY) or {}


def current_source(conn: psycopg.Connection) -> str:
    return source_state(conn).get("source") or LASTFM


def source_since(conn: psycopg.Connection) -> datetime | None:
    """Corte con la API de Last.fm; None si la fuente sigue siendo Last.fm."""
    state = source_state(conn)
    return datetime.fromisoformat(state["since"]) if state.get("since") else None
