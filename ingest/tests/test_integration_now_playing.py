"""Integración: «Ahora suena» guarda la canción y respeta su cuota."""

from datetime import UTC, datetime, timedelta

import pytest

from sona_ingest import now_playing as npl
from sona_ingest.db import get_state, set_state
from sona_ingest.enrich import GET_BUDGET_KEY, SPOTIFY_PAUSE_KEY
from sona_ingest.spotify import SpotifyBlocked

from .test_integration_analytics import URL, db  # noqa: F401  (db es una fixture)
from .test_now_playing import payload

pytestmark = pytest.mark.skipif(not URL, reason="sin TEST_DATABASE_URL")


class Client:
    def __init__(self, response=None, error=None):
        self.response, self.error, self.calls = response, error, 0

    def get(self, path):
        assert path == npl.PATH
        self.calls += 1
        if self.error:
            raise self.error
        return self.response


def test_guarda_lo_que_suena_y_recuerda_la_ultima(db):
    st = npl.refresh_now_playing(db, lambda _c: Client(payload()))
    assert st["status"] == "ok" and st["current"]["track"] == "Canción" and st["last"]["seen_at"]
    assert get_state(db, GET_BUDGET_KEY)["used"] == 1 and get_state(db, npl.BUDGET_KEY)["used"] == 1
    st = npl.refresh_now_playing(db, lambda _c: Client({}))   # ya no suena nada
    assert st["current"] is None and st["last"]["track"] == "Canción"
    assert get_state(db, npl.STATE_KEY)["last"]["track"] == "Canción"


def test_maximo_diario_propio(db):
    set_state(db, npl.BUDGET_KEY, {"window_start": datetime.now(UTC).isoformat(),
                                   "used": npl.NOW_PLAYING_DAILY_LIMIT})
    client = Client(payload())
    assert npl.refresh_now_playing(db, lambda _c: client)["status"] == "quota"
    assert client.calls == 0


def test_spotify_en_pausa_bloqueado_o_con_error(db):
    set_state(db, SPOTIFY_PAUSE_KEY, {"reason": "prueba"})
    assert npl.refresh_now_playing(db, lambda _c: Client(payload()))["status"] == "spotify_paused"
    db.execute("delete from ingest_state where key = %s", (SPOTIFY_PAUSE_KEY,))
    until = datetime.now(UTC) + timedelta(hours=2)
    st = npl.refresh_now_playing(db, lambda _c: Client(error=SpotifyBlocked(until, 7200, npl.PATH)))
    assert st["status"] == "error: SpotifyBlocked"
    assert get_state(db, GET_BUDGET_KEY)["used"] > 500       # no insiste hasta que acabe la ventana
    client = Client(payload())
    assert npl.refresh_now_playing(db, lambda _c: client)["status"] == "quota" and client.calls == 0
