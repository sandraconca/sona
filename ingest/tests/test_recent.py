"""Captura de recently-played: funciones puras (recent.py)."""
from datetime import UTC, datetime, timedelta

from sona_ingest.recent import choose_mode, estimated_start, parse_recently_played


def _item(played_at, track_id="t1", context=None, **track):
    return {
        "played_at": played_at,
        "context": context,
        "track": {
            "id": track_id, "name": track.get("name", "Sal"), "duration_ms": 200_000, "explicit": False,
            "type": "track",
            "artists": [{"id": "a1", "name": "Marea Baja"}],
            "album": {"id": "al1", "name": "Costa norte", "album_type": "album", "artists": [],
                      "release_date": "2026-01-01", "release_date_precision": "day", "images": []},
        },
    }


def test_parse_ignora_nulos_y_lee_el_contexto():
    payload = {"items": [
        _item("2026-10-24T10:00:00.123Z", context={"type": "playlist", "uri": "spotify:playlist:x"}),
        {"played_at": "2026-10-24T09:00:00Z", "track": None},
        _item("2026-10-24T08:00:00Z", track_id="t2"),
    ]}
    plays = parse_recently_played(payload)
    assert [p.track.id for p in plays] == ["t1", "t2"]
    assert plays[0].played_at == datetime(2026, 10, 24, 10, 0, 0, 123000, tzinfo=UTC)
    assert (plays[0].context_type, plays[0].context_uri) == ("playlist", "spotify:playlist:x")
    assert plays[1].context_type is None and plays[0].track.album.name == "Costa norte"


def test_inicio_estimado():
    t = datetime(2026, 10, 24, 10, 0, tzinfo=UTC)
    assert estimated_start(t, 200_000, "end") == t - timedelta(seconds=200)
    assert estimated_start(t, 200_000, "start") == t
    assert estimated_start(t, None, "end") == t       # sin duración no se puede restar


def test_calibracion_elige_la_hipotesis_con_menor_mediana():
    # Si played_at fuera el final, restar la duración deja diferencias pequeñas
    assert choose_mode(diffs_start=[-200, -190, -210], diffs_end=[2, -1, 3]) == "end"
    assert choose_mode(diffs_start=[1, 2, -1], diffs_end=[201, 199, 203]) == "start"
    assert choose_mode([], []) == "end"
