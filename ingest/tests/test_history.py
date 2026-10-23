"""Tests del historial ampliado: privacidad, plataforma y reglas del cruce."""

import pytest

from sona_ingest.history import assign_one_to_one, classify, parse_record, platform_family

RECORD = {
    "ts": "2023-03-10T20:04:00Z",
    "platform": "iOS 16.3 (iPhone14,5)",
    "ms_played": 240000,
    "conn_country": "ES",
    "ip_addr": "203.0.113.7",
    "master_metadata_track_name": "Copenhague",
    "master_metadata_album_artist_name": "Vetusta Morla",
    "master_metadata_album_album_name": "Un Día en el Mundo",
    "spotify_track_uri": "spotify:track:abc123",
    "episode_name": None, "episode_show_name": None, "spotify_episode_uri": None,
    "audiobook_title": None, "audiobook_uri": None, "audiobook_chapter_uri": None, "audiobook_chapter_title": None,
    "reason_start": "trackdone", "reason_end": "trackdone",
    "shuffle": False, "skipped": False, "offline": False, "offline_timestamp": 1678478400,
    "incognito_mode": False,
}


def test_parse_descarta_datos_sensibles_y_calcula_el_inicio():
    row = parse_record(RECORD)
    values = [str(v) for v in vars(row).values()]
    assert not any("203.0.113.7" in v or v == "ES" or "iPhone" in v for v in values)
    assert row.platform == "ios"
    assert row.started_at.isoformat() == "2023-03-10T20:00:00+00:00"   # ts − 4 min
    assert row.artist_name == "Vetusta Morla"


def test_podcasts_y_audiolibros_fuera():
    episode = {**RECORD, "spotify_track_uri": None, "spotify_episode_uri": "spotify:episode:x"}
    book = {**RECORD, "spotify_track_uri": None, "audiobook_uri": "spotify:audiobook:y"}
    assert parse_record(episode) is None and parse_record(book) is None


@pytest.mark.parametrize("raw, family", [
    ("iOS 12.1 (iPhone10,6)", "ios"), ("Android OS 9 API 28 (samsung, SM-G960F)", "android"),
    ("android", "android"), ("Windows 10 (10.0.19041; x64)", "windows"), ("cast_to_device", "cast"),
    ("Partner sonos_one Sonos One", "partner"), ("web_player windows 10", "web"),
    ("not_applicable", None), ("unknown", None), (None, None), ("PlayStation 4", "otra"),
])
def test_familia_de_plataforma(raw, family):
    assert platform_family(raw) == family


# --- Niveles del cruce ----------------------------------------------------

def test_nivel_a_exacto():
    assert classify(3, "copenhague", "vetusta morla", "copenhague", "vetusta morla") == "A"


def test_nivel_a_aprox_con_solo_titulo_o_solo_artista():
    # Last.fm autocorrige el artista (cirílico → latino): el título basta a ±10 s
    assert classify(-4, "dancing lasha tumbai", "verka serduchka", "dancing lasha tumbai", "верка сердючка") == "A_aprox"
    # El título cambia ("feat." quitado de otra forma), el artista coincide
    assert classify(8, "me", "taylor swift", "me feat brendon urie", "taylor swift") == "A_aprox"


def test_nivel_a_aprox_por_similitud():
    assert classify(2, "a 1000 times", "hamilton leithauser", "a 1000 times", "hamilton leithauser rostam") == "A_aprox"
    assert classify(2, "tu que vienes a rondarme", "maria arnal", "tu que vienes a rondarme", "maria arnal i marcel bages") == "A_aprox"


def test_solo_artista_exige_que_un_titulo_contenga_al_otro():
    # Pistas vecinas del mismo disco en el mismo segundo: NO
    assert classify(1, "faded", "kim petras", "heart to break", "kim petras") is None
    # Un título contiene al otro: SÍ
    assert classify(1, "yellow flicker beat from the hunger games mockingjay part 1", "lorde",
                    "yellow flicker beat", "lorde") == "A_aprox"


def test_sin_parecido_no_empareja_ni_a_10_s():
    assert classify(1, "song a", "artist x", "otra cosa", "otro grupo") is None


def test_nivel_b_exige_titulo_y_artista():
    assert classify(120, "copenhague", "vetusta morla", "copenhague", "vetusta morla") == "B"
    assert classify(120, "copenhague", "vetusta morla", "copenhague", "otro") is None
    assert classify(301, "copenhague", "vetusta morla", "copenhague", "vetusta morla") is None


def test_uno_a_uno_gana_el_mejor():
    pairs = [
        ("B", 90.0, 1, 100),        # escucha 1 ↔ scrobble 100 (peor)
        ("A", 2.0, 2, 100),         # escucha 2 ↔ scrobble 100 (mejor: se queda el scrobble)
        ("A", 5.0, 1, 101),         # escucha 1 puede ir con el 101
        ("A_aprox", 1.0, 2, 101),   # escucha 2 ya está usada
    ]
    assert sorted(assign_one_to_one(pairs)) == [(1, 101, "A", 5.0), (2, 100, "A", 2.0)]
