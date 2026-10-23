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
    assert q(conn, "select count(*) from fact_stream where platform = 'android'") == 5

    counts = match_history(conn)
    assert counts["A"] == 1 and counts["B"] == 1
    assert q(conn, "select count(*) from history_match") == 2
    # No toca dim_track
    assert q(conn, "select count(*) from dim_track where spotify_track_id is not null") == 0

    report = tmp_path / "historial.md"
    write_history_report(conn, report)
    text = report.read_text(encoding="utf-8")
    assert "**1** escuchas" in text            # anterior al primer scrobble
    assert "Pistas con un ID propuesto: **1**" in text
    assert "203.0.113.7" not in text
