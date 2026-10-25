"""Tests de tags de Last.fm: parseo, umbral y lista de exclusión."""

from sona_ingest.lastfm import parse_artist_listeners, parse_artist_stats, parse_top_tags
from sona_ingest.tags import load_exclusions, normalize_tag, select_tags


def test_parse_top_tags_y_oyentes():
    payload = {"toptags": {"tag": [{"count": 100, "name": "indie"}, {"count": 3, "name": "seen live"}]}}
    assert parse_top_tags(payload) == [("indie", 100), ("seen live", 3)]
    assert parse_top_tags({"toptags": {"tag": {"count": 50, "name": "pop"}}}) == [("pop", 50)]
    assert parse_top_tags({"toptags": {"tag": []}}) == []
    assert parse_artist_listeners({"artist": {"stats": {"listeners": "1234567"}}}) == 1234567
    assert parse_artist_listeners({"artist": {"stats": {}}}) is None
    assert parse_artist_stats({"artist": {"stats": {"listeners": "10", "playcount": "250"}}}) == (10, 250)
    assert parse_artist_stats({}) == (None, None)


def test_select_tags_umbral_normalizacion_y_duplicados():
    raw = [("Indie Pop", 100), ("indie pop", 40), ("Hip_Hop", 30), ("rock", 9), ("  ", 50)]
    assert select_tags(raw) == [("indie pop", 100), ("hip hop", 30)]


def test_normalize_tag_respeta_guiones():
    assert normalize_tag("Hip-Hop") == "hip-hop"
    assert normalize_tag("Hip Hop") == "hip hop"


def test_fichero_de_exclusiones(tmp_path):
    f = tmp_path / "excl.txt"
    f.write_text("# comentario\n\nSeen Live\nre:^[0-9]{4}$\n  favorites  \n", encoding="utf-8")
    ex = load_exclusions(f)
    assert ex.exact == ["seen live", "favorites"]
    assert ex.regex == ["^[0-9]{4}$"]


def test_fichero_real_de_exclusiones_se_lee():
    ex = load_exclusions()
    assert "seen live" in ex.exact and ex.regex
