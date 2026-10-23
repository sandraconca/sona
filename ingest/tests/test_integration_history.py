"""Integración (Postgres desechable): carga del historial, cruce e informe."""

import json
from datetime import timedelta

import pytest

from sona_ingest.history import load_history, match_history, write_history_report

from .test_integration_enrich import T0, URL, conn, q  # noqa: F401  (conn es una fixture)

pytestmark = pytest.mark.skipif(not URL, reason="sin TEST_DATABASE_URL")


def rec(start, ms, track, artist, uri, album="Álbum"):
    end = start + timedelta(milliseconds=ms)
    return {
        "ts": end.strftime("%Y-%m-%dT%H:%M:%SZ"), "ms_played": ms, "platform": "Android OS 9 API 28 (x, y)",
        "conn_country": "ES", "ip_addr": "203.0.113.7", "incognito_mode": False, "offline_timestamp": 0,
        "master_metadata_track_name": track, "master_metadata_album_artist_name": artist,
        "master_metadata_album_album_name": album, "spotify_track_uri": uri,
        "reason_start": "trackdone", "reason_end": "trackdone", "shuffle": False, "skipped": False, "offline": False,
    }


def test_carga_cruce_e_informe(conn, tmp_path):
    # En el fixture: 5 scrobbles de "Bohemian Rhapsody - Remastered 2011" (Queen) cada 5 min desde T0+5 min,
    # 3 de "Canción A", 2 de "Canción B", 4 de "Rareza", 1 de "Cola Larga".
    first = conn.execute("select min(played_at_utc) from fact_scrobble").fetchone()[0]
    records = [
        rec(first - timedelta(seconds=3), 200000, "Bohemian Rhapsody - Remastered 2011", "Queen", "spotify:track:br"),   # A
        rec(first + timedelta(minutes=5, seconds=-120), 200000, "Bohemian Rhapsody", "Queen", "spotify:track:br"),     # B (pausa)
        rec(first - timedelta(days=30), 200000, "Antes de Last.fm", "Nadie", "spotify:track:old"),                     # anterior
        rec(first + timedelta(minutes=10), 5000, "Bohemian Rhapsody", "Queen", "spotify:track:br"),                    # < 30 s
        rec(first + timedelta(hours=10), 200000, "Bohemian Rhapsody", "Queen", "spotify:track:br"),                    # sin scrobble
        {"ts": "2024-01-01T00:00:00Z", "ms_played": 1000, "spotify_track_uri": None,
         "spotify_episode_uri": "spotify:episode:x", "ip_addr": "203.0.113.7"},                                          # podcast
    ]
    d = tmp_path / "hist"
    d.mkdir()
    (d / "Streaming_History_Audio_2024.json").write_text(json.dumps(records + records[:1]), encoding="utf-8")

    stats = load_history(conn, d)
    assert stats["filas nuevas en fact_stream"] == 5          # el duplicado exacto y el podcast no entran
    assert load_history(conn, d)["filas nuevas en fact_stream"] == 0   # idempotente
    assert q(conn, "select count(*) from v_stream where platform = 'android'") == 5
    assert q(conn, "select count(*) from stream_code where kind = 'platform'") == 1      # un solo código

    counts = match_history(conn)
    assert counts["A"] == 1 and counts["B"] == 1
    assert q(conn, "select count(*) from history_match") == 2
    # No toca dim_track
    assert q(conn, "select count(*) from dim_track where spotify_track_id is not null") == 0

    report = tmp_path / "historial.md"
    write_history_report(conn, report)
    _check_report(report)


def _check_report(report):
    text = report.read_text(encoding="utf-8")
    assert "**1** escuchas" in text            # anterior al primer scrobble
    assert "Pistas con un ID propuesto: **1**" in text
    assert "203.0.113.7" not in text


def test_aplicar_ids_y_completar_por_get(conn, tmp_path):
    from sona_ingest.enrich import Limits, run_spotify, sync_tasks
    from sona_ingest.history import apply_history_ids

    from .test_integration_enrich import FakeSpotify, sp_track

    first = conn.execute("select min(played_at_utc) from fact_scrobble").fetchone()[0]
    d = tmp_path / "hist"
    d.mkdir()
    records = [
        rec(first - timedelta(seconds=2), 200000, "Bohemian Rhapsody - Remastered 2011", "Queen", "spotify:track:br"),
        # Nivel C: "Rareza" no casa por hora, pero el título y el artista coinciden con una URI escuchada
        rec(first + timedelta(days=3), 200000, "Rareza", "Desconocido", "spotify:track:rz"),
    ]
    (d / "Streaming_History_Audio_2024.json").write_text(json.dumps(records), encoding="utf-8")
    load_history(conn, d)
    match_history(conn)
    sync_tasks(conn)
    # Simula un ID previo por búsqueda distinto: gana el historial
    conn.execute("update dim_track set spotify_track_id = 'viejo', spotify_id_source = 'search' "
                 "where name like 'Bohemian%%'")

    stats = apply_history_ids(conn)
    assert stats["history · cambia"] == 1 and stats["history_name · nuevo"] == 1
    assert q(conn, "select spotify_track_id || '/' || spotify_id_source from dim_track where name like 'Bohemian%%'") == "br/history"
    assert q(conn, "select spotify_track_id || '/' || spotify_id_source from dim_track where name = 'Rareza'") == "rz/history_name"

    class ById(FakeSpotify):
        def track(self, track_id):
            self._count()
            self.got = getattr(self, "got", []) + [track_id]
            # Spotify devuelve otro ID (relinking): debe conservarse el del historial
            return sp_track("relinked-" + track_id, "X", "Queen" if track_id == "br" else "Desconocido", "Álbum")

    fake = ById()
    c = run_spotify(conn, lambda: fake, Limits(max_requests=100, max_searches=0))
    assert sorted(fake.got) == ["br", "rz"] and c["track_gets"] == 2
    assert fake.searched == []                                   # ninguna búsqueda para pistas con ID
    assert q(conn, "select spotify_track_id from dim_track where name like 'Bohemian%%'") == "br"
    assert q(conn, "select duration_ms from dim_track where name = 'Rareza'") == 210000
    assert q(conn, "select spotify_artist_id from dim_artist where name = 'Queen'") == "sp-Queen"
