"""Tests de parseo de respuestas de Last.fm y de los reintentos del cliente.

Las respuestas de ejemplo están en tests/fixtures/ (formato real de la API,
con datos inventados). Ninguna prueba llama a Internet.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from sona_ingest.lastfm import (
    LastfmClient,
    LastfmError,
    parse_recent_tracks,
    parse_user_info,
)

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


# --- Parseo -------------------------------------------------------------

def test_pagina_normal():
    page = parse_recent_tracks(load("recent_tracks_page.json"))

    assert (page.page, page.total_pages, page.total) == (1, 1234, 246800)
    # 4 elementos: "sonando ahora" y "sin artista" se descartan
    assert [s.track_name for s in page.scrobbles] == [
        "Bohemian Rhapsody - Remastered 2011",
        "Demo en casa",
    ]


def test_scrobble_completo():
    queen = parse_recent_tracks(load("recent_tracks_page.json")).scrobbles[0]

    assert queen.played_at_utc == datetime(2024, 10, 20, 12, 0, tzinfo=UTC)
    assert queen.artist_name == "Queen"
    assert queen.artist_mbid == "0383dadf-2a4e-4d10-a46a-e9e041da8eb3"
    assert queen.album_name == "A Night at the Opera (2011 Remaster)"
    assert queen.track_mbid == "b1a9c0e9-d987-4042-ae91-78d6a3267d69"
    assert queen.image_url.endswith("/300x300/bbb.jpg")  # la más grande


def test_campos_vacios_y_portada_de_relleno():
    demo = parse_recent_tracks(load("recent_tracks_page.json")).scrobbles[1]

    assert demo.artist_name == "Artista Pequeño"
    assert demo.artist_mbid is None      # "" → None
    assert demo.track_mbid is None
    assert demo.album_name is None       # scrobble sin álbum
    assert demo.image_url is None        # la estrella gris no cuenta como portada


def test_un_solo_resultado_viene_como_objeto():
    page = parse_recent_tracks(load("recent_tracks_single.json"))

    assert len(page.scrobbles) == 1
    assert page.scrobbles[0].played_at_utc == datetime(2008, 1, 1, tzinfo=UTC)


def test_pagina_vacia():
    page = parse_recent_tracks(load("recent_tracks_empty.json"))

    assert page.scrobbles == []
    assert page.total_pages == 0


def test_user_info():
    info = parse_user_info(load("user_info.json"))

    assert info.playcount == 246800
    assert info.registered_at == datetime(2008, 1, 1, tzinfo=UTC)


# --- Cliente: reintentos -----------------------------------------------

class FakeResponse:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def json(self):
        if self._payload is None:
            raise ValueError("no es JSON")
        return self._payload


class FakeSession:
    """Devuelve las respuestas preparadas, una por llamada."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.headers = {}

    def get(self, url, params=None, timeout=None):
        self.calls.append(params)
        return self.responses.pop(0)


def make_client(responses):
    sleeps = []
    client = LastfmClient(
        "clave-secreta", "usuaria",
        session=FakeSession(responses),
        sleep=sleeps.append,          # no esperamos de verdad: solo anotamos
        clock=lambda: 0.0,
    )
    return client, sleeps


def test_reintenta_ante_rate_limit_y_error_500():
    client, sleeps = make_client([
        FakeResponse(load("error_rate_limit.json"), status=429),
        FakeResponse(None, status=500),
        FakeResponse(load("user_info.json")),
    ])

    assert client.user_info().playcount == 246800
    assert len(client.session.calls) == 3
    backoffs = [s for s in sleeps if s >= 1]  # descarta las pausas del rate limit
    assert len(backoffs) == 2 and backoffs[1] > backoffs[0]  # backoff creciente


def test_no_reintenta_errores_permanentes():
    client, _ = make_client([FakeResponse(load("error_invalid_key.json"), status=403)])

    with pytest.raises(LastfmError) as exc:
        client.user_info()
    assert exc.value.code == 10
    assert len(client.session.calls) == 1


def test_se_rinde_tras_max_reintentos():
    client, _ = make_client([FakeResponse(None, status=503)] * 6)

    with pytest.raises(LastfmError):
        client.user_info()
    assert len(client.session.calls) == 6


def test_recorre_todas_las_paginas_del_rango():
    def pagina(n, total):
        return {"recenttracks": {"track": [], "@attr": {"page": str(n), "totalPages": str(total), "total": "0"}}}

    client, _ = make_client([FakeResponse(pagina(1, 3)), FakeResponse(pagina(2, 3)), FakeResponse(pagina(3, 3))])

    pages = list(client.iter_recent_tracks(from_ts=100, to_ts=200))
    assert [p.page for p in pages] == [1, 2, 3]
    assert all(c["from"] == 100 and c["to"] == 200 for c in client.session.calls)
    assert all(c["limit"] == 200 for c in client.session.calls)


def test_la_api_key_no_aparece_en_los_errores():
    import requests

    class SessionQueFalla(FakeSession):
        def get(self, url, params=None, timeout=None):
            raise requests.ConnectionError(f"fallo en /2.0/?api_key={params['api_key']}")

    client = LastfmClient("clave-secreta", "u", session=SessionQueFalla([]),
                          max_retries=2, sleep=lambda s: None)
    with pytest.raises(LastfmError) as exc:
        client.user_info()
    assert "clave-secreta" not in str(exc.value)


def test_el_mas_de_los_nombres_se_codifica_dos_veces():
    # Last.fm decodifica dos veces: "+" debe llegarle como %252B (requests codifica el %)
    client, _ = make_client([FakeResponse({"artist": {"stats": {"listeners": "5", "playcount": "9"}}})])
    assert client.artist_stats("Florence + the Machine") == (5, 9)
    assert client.session.calls[0]["artist"] == "Florence %2B the Machine"


def test_limite_total_de_tiempo_impide_empezar_otra_pagina():
    now = [0.0]
    session = FakeSession([])
    client = LastfmClient("secreto", "u", session=session, clock=lambda: now[0], deadline_seconds=5)
    now[0] = 6.0
    with pytest.raises(LastfmError, match="tiempo máximo"):
        client.recent_tracks_page()
    assert session.calls == []


@pytest.mark.parametrize("name, sent", [
    ("Simon & Garfunkel", "Simon & Garfunkel"),         # & / # ? comillas y acentos: tal cual
    ("AC/DC", "AC/DC"),
    ("#1 Dads", "#1 Dads"),
    ("? & the Mysterians", "? & the Mysterians"),
    ("Guns N' Roses", "Guns N' Roses"),
    ('"Weird Al" Yankovic', '"Weird Al" Yankovic'),
    ("Beyoncé", "Beyoncé"),
    ("Dan + Shay", "Dan %2B Shay"),                     # el + y el % se codifican otra vez
    ("100% Funk", "100%25 Funk"),
    ("50%+1", "50%25%2B1"),
])
def test_caracteres_especiales_en_nombres(name, sent):
    client, _ = make_client([FakeResponse({"artist": {"stats": {}}})])
    client.artist_stats(name)
    assert client.session.calls[0]["artist"] == sent
