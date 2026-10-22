"""Tests de las reglas nuevas: texto de búsqueda, dúos, unificación y
exclusión de tags (incluidos los ficheros reales de ingest/)."""

import pytest

from sona_ingest.normalize import norm_match, norm_query, split_collab
from sona_ingest.tags import Exclusions, build_tag_map, group_key, load_exclusions, load_synonyms


# --- Búsqueda en Spotify ------------------------------------------------

def test_norm_query_quita_ampersand_en_vez_de_traducirlo():
    assert norm_query("Despair, Hangover & Ecstasy") == "despair hangover ecstasy"
    assert norm_match("Despair, Hangover & Ecstasy") == "despair hangover and ecstasy"
    assert norm_query("Florence + the Machine") == "florence the machine"


def test_unplugged_es_version():
    assert norm_match("Shake It Out (MTV Unplugged, 2012)") == "shake it out"


@pytest.mark.parametrize("artist, parts", [
    ("Hamilton Leithauser + Rostam", ["hamilton leithauser", "rostam"]),
    ("Maria Arnal i Marcel Bagés", ["maria arnal", "marcel bagés"]),
    ("Michel Fugain & Le Big Bazar", ["michel fugain", "le big bazar"]),
    ("Queen", ["queen"]),
    ("Iván Ferreiro", ["iván ferreiro"]),   # una "i" dentro de una palabra no separa
])
def test_split_collab(artist, parts):
    assert split_collab(artist) == parts


# --- Tags ---------------------------------------------------------------

def test_group_key():
    assert group_key("Hip-Hop") == group_key("hip hop") == group_key("hiphop") == "hiphop"


def test_unifica_por_regla_y_muestra_la_forma_mas_frecuente():
    m = build_tag_map([("hip-hop", 395), ("hip hop", 192), ("hiphop", 8), ("pop", 10)], Exclusions([], []), {})
    assert m == {"hip-hop": "hip-hop", "hip hop": "hip-hop", "hiphop": "hip-hop", "pop": "pop"}


def test_sinonimos_usan_el_nombre_del_fichero(tmp_path):
    f = tmp_path / "s.txt"
    f.write_text("# c\nrnb: r&b, rhythm and blues\n", encoding="utf-8")
    m = build_tag_map([("rnb", 324), ("r&b", 7), ("rhythm and blues", 15), ("r-n-b", 1)],
                      Exclusions([], []), load_synonyms(f))
    assert set(m.values()) == {"rnb"} and len(m) == 4


def test_exclusion_por_clave_y_regex():
    ex = Exclusions(["seen live"], [r"^(19|20)[0-9]0'?s$"])
    m = build_tag_map([("seen-live", 5), ("1980s", 3), ("rock", 9)], ex, {})
    assert m == {"rock": "rock"}


@pytest.mark.parametrize("tag", [
    "spanish", "spain", "united states", "español", "catalan", "mexico", "new zealand", "puerto rico",
    "80s", "2010s", "1975", "10s",
    "chill", "sad", "beautiful", "romantic", "melancholy",
    "my top songs", "favorites", "seen live", "upcoming album 2022", "funk add to lidarr batch 22",
    "female vocalists", "c", "3-5",
])
def test_reglas_reales_excluyen(tag):
    assert load_exclusions().excludes(tag)


@pytest.mark.parametrize("tag", [
    "latin", "spanish pop", "k-pop", "rock argentino", "chillout", "pop", "indie", "flamenco",
    "uk garage", "latin pop", "chill beats", "dark ambient",
])
def test_reglas_reales_mantienen(tag):
    assert not load_exclusions().excludes(tag)


def test_sinonimos_reales():
    syn = load_synonyms()
    assert syn[group_key("r&b")] == "rnb"
    assert syn[group_key("latino")] == "latin"
