"""Tests del cliente de Spotify y del emparejamiento (sin llamar a Internet)."""

from datetime import date

import pytest

from sona_ingest.spotify import (
    SpAlbum,
    SpArtist,
    SpArtistRef,
    SpotifyAuthError,
    SpotifyBlocked,
    SpotifyClient,
    SpTrack,
    parse_release_date,
    parse_track_search,
    pick_artist,
    pick_track,
)


def track(name, artists, album="Album", album_type="album", id_="t"):
    return SpTrack(
        id=id_, name=name, duration_ms=200000, explicit=False,
        artists=[SpArtistRef(f"a-{a}", a) for a in artists],
        album=SpAlbum(f"al-{album}", album, album_type, [], None, None, None, 10),
    )


# --- Emparejamiento -----------------------------------------------------

def test_coincide_con_normalizacion_agresiva_en_ambos_lados():
    # Last.fm: "Bohemian Rhapsody - Remastered 2011" → name_match "bohemian rhapsody"
    cands = [track("Bohemian Rhapsody - Remastered 2011", ["Queen"])]
    assert pick_track(cands, "bohemian rhapsody", "queen") is cands[0]


def test_no_acepta_falsos_positivos():
    cands = [
        track("Bohemian Rhapsody", ["Panic! At The Disco"]),   # otro artista
        track("Bohemian Rhapsody (Remix)", ["Queen"]),         # otra grabación
    ]
    assert pick_track(cands, "bohemian rhapsody", "queen") is None


def test_basta_con_que_coincida_uno_de_los_artistas():
    cands = [track("Despechá", ["Rosalía", "Otro"])]
    assert pick_track(cands, "despecha", "rosalia") is cands[0]


def test_prefiere_el_album_con_el_que_la_escuchas():
    cands = [
        track("Song", ["Artista"], album="Song", album_type="single", id_="single"),
        track("Song", ["Artista"], album="El Disco (Deluxe)", id_="deluxe"),
    ]
    assert pick_track(cands, "song", "artista", album_matches=["el disco"]).id == "deluxe"


def test_evita_recopilatorios_si_hay_alternativa():
    cands = [
        track("Song", ["Artista"], album="Grandes Éxitos 2020", album_type="compilation", id_="comp"),
        track("Song", ["Artista"], album="Original", id_="orig"),
    ]
    assert pick_track(cands, "song", "artista").id == "orig"


def test_sin_otra_opcion_acepta_el_recopilatorio():
    cands = [track("Song", ["Artista"], album="Now 50", album_type="compilation", id_="comp")]
    assert pick_track(cands, "song", "artista").id == "comp"


def test_pick_artist():
    cands = [SpArtist("1", "Queens of the Stone Age", None, []), SpArtist("2", "Queen", "img", ["rock"])]
    assert pick_artist(cands, "queen").id == "2"
    assert pick_artist(cands, "beatles") is None


# --- Parseo -------------------------------------------------------------

def test_parse_busqueda_e_imagen_mas_grande():
    payload = {"tracks": {"items": [None, {
        "id": "t1", "name": "Copenhague", "duration_ms": 254000, "explicit": False,
        "artists": [{"id": "a1", "name": "Vetusta Morla"}],
        "album": {
            "id": "al1", "name": "Un Día en el Mundo", "album_type": "album",
            "artists": [{"id": "a1", "name": "Vetusta Morla"}],
            "release_date": "2008-04", "release_date_precision": "month", "total_tracks": 12,
            "images": [{"url": "s", "width": 64, "height": 64}, {"url": "l", "width": 640, "height": 640}],
        },
    }]}}
    [t] = parse_track_search(payload)
    assert t.album.cover_url == "l"
    assert t.album.release_date == date(2008, 4, 1)
    assert t.artists[0].name == "Vetusta Morla"


@pytest.mark.parametrize("value, expected", [
    ("1975", date(1975, 1, 1)), ("1975-10", date(1975, 10, 1)), ("1975-10-31", date(1975, 10, 31)),
    ("0000", None), (None, None),
])
def test_fechas_de_lanzamiento(value, expected):
    assert parse_release_date(value, None) == expected


# --- Cliente: token, cuota, reintentos ---------------------------------

class R:
    def __init__(self, status=200, payload=None, headers=None):
        self.status_code = status
        self._payload = payload or {}
        self.headers = headers or {}
        self.text = ""

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, gets=(), posts=()):
        self.gets, self.posts = list(gets), list(posts)
        self.get_calls = 0

    def get(self, url, params=None, timeout=None, headers=None):
        self.get_calls += 1
        return self.gets.pop(0)

    def post(self, url, data=None, headers=None, timeout=None):
        return self.posts.pop(0)


def client(gets=(), posts=None, **kw):
    posts = posts if posts is not None else [R(200, {"access_token": "acc"})]
    return SpotifyClient("id", "secret", "refresh-viejo", session=FakeSession(gets, posts),
                         sleep=lambda s: None, clock=lambda: 0.0, **kw)


def test_guarda_el_refresh_token_si_spotify_lo_rota():
    saved = []
    c = client(posts=[R(200, {"access_token": "acc", "refresh_token": "refresh-nuevo"})],
               on_new_refresh_token=saved.append)
    c.refresh_access_token()
    assert saved == ["refresh-nuevo"] and c.refresh_token == "refresh-nuevo"


def test_no_guarda_nada_si_no_hay_rotacion():
    saved = []
    c = client(on_new_refresh_token=saved.append)
    c.refresh_access_token()
    assert saved == []


def test_refresh_token_invalido():
    c = client(posts=[R(400, {"error": "invalid_grant"})])
    with pytest.raises(SpotifyAuthError):
        c.refresh_access_token()


def test_429_largo_bloquea():
    c = client(gets=[R(429, headers={"Retry-After": "7200"})])
    with pytest.raises(SpotifyBlocked) as exc:
        c.get("/search")
    assert exc.value.retry_after_s == 7200


def test_429_corto_espera_y_reintenta():
    c = client(gets=[R(429, headers={"Retry-After": "5"}), R(200, {"ok": 1})])
    assert c.get("/search") == {"ok": 1}
    assert c.requests_made == 2  # cuentan las dos peticiones para el presupuesto


def test_401_renueva_el_token_una_vez():
    c = client(gets=[R(401), R(200, {"ok": 1})],
               posts=[R(200, {"access_token": "a1"}), R(200, {"access_token": "a2"})])
    assert c.get("/artists/x") == {"ok": 1}


def test_reintenta_errores_500():
    c = client(gets=[R(502), R(500), R(200, {"ok": 1})])
    assert c.get("/artists/x") == {"ok": 1}


def test_403_es_fatal_y_no_se_reintenta():
    from sona_ingest.spotify import SpotifyFatalError

    c = client(gets=[R(403)])
    with pytest.raises(SpotifyFatalError):
        c.get("/search")
    assert c.requests_made == 1


def test_429_sin_retry_after_bloquea_una_hora():
    c = client(gets=[R(429)])
    with pytest.raises(SpotifyBlocked) as exc:
        c.get("/search")
    assert exc.value.retry_after_s == 3600


def test_401_dos_veces_es_fatal():
    """Primer 401 = token caducado: se renueva y se reintenta. Si vuelve a dar 401, es fatal."""
    from sona_ingest.spotify import SpotifyFatalError

    c = client(gets=[R(401), R(401)],
               posts=[R(200, {"access_token": "a1"}), R(200, {"access_token": "a2"})])
    with pytest.raises(SpotifyFatalError):
        c.get("/search")
    assert c.requests_made == 2


def test_cuenta_busquedas_y_motivo_del_429():
    c = client(gets=[R(200, {}), R(200, {}),
                     R(429, {"error": {"status": 429, "reason": "QUOTA_EXCEEDED"}}, {"Retry-After": "86154"})])
    c.get("/search")
    c.get("/artists/x")
    with pytest.raises(SpotifyBlocked) as exc:
        c.get("/search")
    assert (c.search_requests, c.requests_made) == (2, 3)
    assert (exc.value.path, exc.value.reason, exc.value.retry_after_s) == ("/search", "QUOTA_EXCEEDED", 86154)
