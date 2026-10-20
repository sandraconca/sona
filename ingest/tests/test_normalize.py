"""Tests de normalización de nombres."""

import pytest

from sona_ingest.normalize import norm_match, norm_safe


# --- norm_safe: identidad en la base de datos ---------------------------

@pytest.mark.parametrize(
    "a, b",
    [
        ("Bohemian Rhapsody", "  bohemian   RHAPSODY "),   # mayúsculas y espacios
        ("Don’t Stop Me Now", "Don't Stop Me Now"),        # comilla tipográfica
        ("Beyoncé", "Beyoncé"),                      # misma letra en dos formas Unicode
        ("Ｒａｄｉｏｈｅａｄ", "Radiohead"),                  # caracteres de ancho completo
        ("Song – Intro", "Song - Intro"),                  # guion largo
    ],
)
def test_norm_safe_unifica_variantes_inofensivas(a, b):
    assert norm_safe(a) == norm_safe(b)


@pytest.mark.parametrize(
    "a, b",
    [
        ("Beyoncé", "Beyonce"),                          # la tilde se respeta
        ("Song", "Song - Remastered 2011"),              # las versiones no se fusionan aquí
        ("Song", "Song (feat. Artist B)"),
    ],
)
def test_norm_safe_no_fusiona_cosas_distintas(a, b):
    assert norm_safe(a) != norm_safe(b)


@pytest.mark.parametrize("vacio", [None, "", "   ", "\t\n"])
def test_norm_safe_vacio_es_none(vacio):
    assert norm_safe(vacio) is None


# --- norm_match: búsqueda en Spotify -----------------------------------

@pytest.mark.parametrize(
    "raw, expected",
    [
        ("Here Comes The Sun - Remastered 2009", "here comes the sun"),
        ("Here Comes The Sun - 2019 Mix", "here comes the sun 2019 mix"),   # "mix" no es versión
        ("Song (2011 Remaster)", "song"),
        ("Song [Remastered]", "song"),
        ("Song - Live at Wembley 1986", "song"),
        ("Song [Live]", "song"),
        ("Song - En Directo", "song"),
        ("Song (feat. Artist B)", "song"),
        ("Song (with Artist B)", "song"),
        ("Song feat. Artist B", "song"),
        ("Artista ft. Otro", "artista"),
        ("Song - Radio Edit", "song"),
        ("Album (Deluxe Edition)", "album"),
        ("Album (Edición Especial)", "album"),
        ("Beyoncé", "beyonce"),
        ("Simon & Garfunkel", "simon and garfunkel"),
        ("Don’t Stop Me Now", "don t stop me now"),
        # Lo que NO debe quitar:
        ("Song (Remix)", "song remix"),
        ("Song (Acoustic)", "song acoustic"),
        ("Pt. 1 - Intro", "pt 1 intro"),
        ("Liveforever", "liveforever"),                  # "live" solo como palabra entera
    ],
)
def test_norm_match(raw, expected):
    assert norm_match(raw) == expected


def test_norm_match_unifica_versiones_de_la_misma_cancion():
    variantes = [
        "Bohemian Rhapsody",
        "Bohemian Rhapsody - Remastered 2011",
        "Bohemian Rhapsody (Live)",
        "BOHEMIAN RHAPSODY [2011 Remaster]",
    ]
    assert {norm_match(v) for v in variantes} == {"bohemian rhapsody"}


def test_norm_match_no_devuelve_vacio():
    assert norm_match("(Live)") == "live"
    assert norm_match("!!!") == "!!!"
    assert norm_match(None) is None
