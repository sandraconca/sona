"""Integración: captura de recently-played → calibración → emparejamiento →
ID de Spotify para la pista nueva (recent.py), con un cliente simulado."""

from datetime import UTC, datetime, timedelta

import pytest

from sona_ingest import recent
from sona_ingest.enrich import _apply_track

from .test_integration_analytics import MAD, URL, db, load  # noqa: F401  (db es una fixture)

pytestmark = pytest.mark.skipif(not URL, reason="sin TEST_DATABASE_URL")


class FakeClient:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    def get(self, path, **params):
        self.calls.append((path, params))
        return self.payload


def _payload(played_at: datetime, track_id="sp1"):
    return {"items": [{
        "played_at": played_at.astimezone(UTC).isoformat().replace("+00:00", "Z"),
        "context": {"type": "album", "uri": "spotify:album:al1"},
        "track": {
            "id": track_id, "name": "Sal", "duration_ms": 200_000, "explicit": False, "type": "track",
            "artists": [{"id": "ar1", "name": "Marea Baja"}],
            "album": {"id": "al1", "name": "Costa norte", "album_type": "album",
                      "artists": [{"id": "ar1", "name": "Marea Baja"}],
                      "release_date": "2026-01-01", "release_date_precision": "day",
                      "images": [{"url": "https://i.scdn.co/image/x", "width": 640, "height": 640}]},
        },
    }]}


def test_ciclo_completo(db):
    # Scrobble hace una hora (Last.fm marca el inicio); Spotify, played_at = final (+200 s)
    start = (datetime.now(MAD) - timedelta(hours=1)).replace(second=0, microsecond=0)
    load(db, [(start.strftime("%Y-%m-%d %H:%M"), "Marea Baja", "Sal", None)])
    client = FakeClient(_payload(start + timedelta(seconds=200)))
    used = []

    new, fresh = recent.capture(db, client, lambda: used.append(1))
    assert new == 1 and used == [1] and "sp1" in fresh
    assert client.calls[0] == ("/me/player/recently-played", {"limit": 50})   # siempre sin cursor
    assert db.execute("select items, new_items, full_page from spotify_recent_run").fetchone() == (1, 1, False)

    cal = recent.calibrate(db)
    assert cal["mode"] == "end" and cal["n"] == 1 and not cal["fiable"]

    assert recent.match(db, cal["mode"])["A"] == 1
    scrobble_id = db.execute("select scrobble_id from fact_scrobble").fetchone()[0]
    assert db.execute("select scrobble_id, abs(diff_s) < 1 from spotify_recent_play").fetchone() == (scrobble_id, True)

    stats = recent.assign(db, fresh, lambda tk, ak, am, sp: _apply_track(db, tk, ak, am, sp, "recently_played"))
    assert stats["completadas sin petición"] == 1
    assert db.execute("select spotify_track_id, spotify_id_source, duration_ms from dim_track").fetchone() == \
        ("sp1", "recently_played", 200_000)

    # Segunda llamada: pide siempre las 50 (sin cursor) y no duplica
    new2, _ = recent.capture(db, client, lambda: None)
    assert new2 == 0 and client.calls[1][1] == {"limit": 50}
    assert recent.coverage(db, start - timedelta(minutes=1))["emparejados"] == 1


def test_sin_respuesta_completa_queda_el_id_para_completar(db):
    start = (datetime.now(MAD) - timedelta(hours=2)).replace(second=0, microsecond=0)
    load(db, [(start.strftime("%Y-%m-%d %H:%M"), "Marea Baja", "Sal", None)])
    recent.capture(db, FakeClient(_payload(start + timedelta(seconds=200), "sp9")), lambda: None)
    recent.match(db, "end")
    # La escucha ya no está en la respuesta de esta ejecución: solo se asigna el ID
    stats = recent.assign(db, {}, lambda *a: pytest.fail("no debería aplicar la pista completa"))
    assert stats["ID asignado (se completa por ID)"] == 1
    assert db.execute("select spotify_track_id, spotify_id_source, enrichment_status from dim_track").fetchone() == \
        ("sp9", "recently_played", "pending")


def test_nombres_de_playlist(db):
    start = (datetime.now(MAD) - timedelta(hours=1)).replace(second=0, microsecond=0)
    load(db, [(start.strftime("%Y-%m-%d %H:%M"), "Marea Baja", "Sal", None)])
    payload = _payload(start + timedelta(seconds=200))
    payload["items"][0]["context"] = {"type": "playlist", "uri": "spotify:playlist:pl1"}
    recent.capture(db, FakeClient(payload), lambda: None)

    class PlaylistClient:
        def get(self, path, **params):
            assert path == "/playlists/pl1" and params == {"fields": "name"}
            return {"name": "Radar de novedades"}

    used = []
    assert recent.resolve_playlists(db, PlaylistClient(), lambda: used.append(1))["done"] == 1
    assert used == [1]
    assert db.execute("select name from spotify_playlist").fetchone()[0] == "Radar de novedades"
    assert recent.resolve_playlists(db, PlaylistClient(), lambda: used.append(1)) == {}   # ya conocida: no la pide
