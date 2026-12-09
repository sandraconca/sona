"""«Ahora suena» desde Spotify: lectura de la respuesta (funciones puras)."""

from sona_ingest.now_playing import parse_current


def payload(is_playing=True, kind="track", **item):
    return {"is_playing": is_playing, "progress_ms": 1000, "currently_playing_type": kind,
            "item": {"type": "track", "id": "t1", "name": "Canción", "duration_ms": 200000,
                     "artists": [{"name": "Artista"}, {"name": "Invitada"}],
                     "album": {"name": "Disco", "images": [
                         {"url": "https://i.scdn.co/image/g", "width": 640},
                         {"url": "https://i.scdn.co/image/m", "width": 300},
                         {"url": "https://i.scdn.co/image/p", "width": 64}]}, **item}}


def test_cancion_que_suena():
    c = parse_current(payload())
    assert (c["track"], c["artist"], c["album"], c["image"], c["is_playing"]) == \
        ("Canción", "Artista", "Disco", "https://i.scdn.co/image/m", True)


def test_nada_podcast_o_anuncio():
    assert parse_current({}) is None                       # 204: no suena nada
    assert parse_current(None) is None
    assert parse_current(payload(kind="episode")) is None
    assert parse_current(payload(kind="ad", type="ad")) is None
    assert parse_current(payload(artists=[])) is None


def test_en_pausa():
    assert parse_current(payload(is_playing=False))["is_playing"] is False
