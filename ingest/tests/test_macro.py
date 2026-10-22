"""Tests de macrogéneros: palabras clave, CSV y elección del principal."""

import pytest

from sona_ingest.macro import (
    MACRO_ORDER,
    NO_GENRE,
    OTHER,
    keyword_macro,
    load_macro_csv,
    macro_for,
    pick_main_macro,
)


@pytest.mark.parametrize("genre, macro", [
    ("reggaeton", "Latina, urbana y flamenco"),
    ("trap latino", "Latina, urbana y flamenco"),       # latina va antes que hip hop
    ("cloud rap", "Hip hop y rap"),
    ("neo-soul", "R&B, soul y jazz"),
    ("indie folk", "Folk, country y cantautor"),        # folk va antes que indie
    ("post-punk", "Rock y punk"),
    ("dubstep", "Electrónica y baile"),                 # "step" antes que "dub" (mundo)
    ("dub", "Reggae y músicas del mundo"),
    ("dark ambient", "Ambient, experimental y clásica"),
    ("soundtrack", "Bandas sonoras y musicales"),
    ("bedroom pop", "Indie y alternativa"),             # indie antes que pop
    ("k-pop", "Pop"),
    ("synthpop", "Pop"),                                # "pop" vale como subcadena
    ("hyperpop", "Pop"),
    ("sanremo", OTHER),                                 # "emo" solo al inicio de palabra
    ("emo rap", "Hip hop y rap"),
    ("copla", OTHER),                                   # sin palabra clave (el CSV la asigna)
])
def test_palabras_clave(genre, macro):
    assert keyword_macro(genre) == macro


def test_csv_real_manda_sobre_las_palabras_clave():
    rows = load_macro_csv()
    assert macro_for("indie rock", rows).macro == "Indie y alternativa"   # la palabra clave diría Rock
    assert macro_for("copla", rows).macro == "Latina, urbana y flamenco"
    assert macro_for("pop", rows).generic and not macro_for("synthpop", rows).generic
    assert all(r.macro in MACRO_ORDER for r in rows.values())


def test_csv_con_macro_invalido(tmp_path):
    f = tmp_path / "m.csv"
    f.write_text("genero,macro,generico\nrock,Rockero,\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_macro_csv(f)


def test_genericos_no_se_acumulan():
    # electronic 80 + dance 70 (genéricos de Electrónica): solo cuenta el mayor, a la mitad → 40
    # frente a synthpop 50 (específico de Pop) → gana Pop
    w = [("Electrónica y baile", 80, True), ("Electrónica y baile", 70, True), ("Pop", 50, False)]
    assert pick_main_macro(w) == "Pop"
    # los específicos sí se suman: house 30 + techno 30 + genérico 80/2 = 100
    w = [("Electrónica y baile", 80, True), ("Electrónica y baile", 30, False),
         ("Electrónica y baile", 30, False), ("Pop", 90, False)]
    assert pick_main_macro(w) == "Electrónica y baile"


def test_csv_de_artistas(tmp_path):
    from sona_ingest.macro import load_artist_csv
    real = load_artist_csv()
    assert ("Taylor Swift", "Pop") in [(a, m) for a, m, _ in real]
    f = tmp_path / "a.csv"
    f.write_text("artista,macro,nota\nAlguien,Popero,\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_artist_csv(f)


def test_genericos_cuentan_la_mitad():
    # pop 100 genérico (= 50) frente a country 60 → Folk
    assert pick_main_macro([("Pop", 100, True), ("Folk, country y cantautor", 60, False)]) == "Folk, country y cantautor"
    # sin la regla de la mitad ganaría Pop
    assert pick_main_macro([("Pop", 100, False), ("Folk, country y cantautor", 60, False)]) == "Pop"


def test_se_suman_los_pesos_por_macro():
    assert pick_main_macro([("Rock y punk", 40, False), ("Rock y punk", 40, False), ("Pop", 70, False)]) == "Rock y punk"


def test_empate_por_orden_de_visualizacion():
    assert pick_main_macro([("Hip hop y rap", 50, False), ("Pop", 50, False)]) == "Pop"


def test_sin_generos():
    assert pick_main_macro([]) == NO_GENRE
