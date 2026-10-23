"""Tests de los tamaños de imagen (parseo de Spotify y derivación por URL)."""

from sona_ingest.images import derive_lastfm, derive_scdn, split_scdn
from sona_ingest.spotify import parse_album, parse_artist

H = "0123456789abcdef01234567"   # identificador de imagen inventado (24 caracteres)


def test_parseo_de_los_tres_tamanos():
    album = parse_album({
        "id": "a", "name": "X", "album_type": "album", "artists": [], "total_tracks": 1,
        "images": [{"url": "u640", "width": 640, "height": 640}, {"url": "u300", "width": 300, "height": 300},
                   {"url": "u64", "width": 64, "height": 64}],
    })
    assert (album.cover_url, album.cover_md, album.cover_sm) == ("u640", "u300", "u64")
    artist = parse_artist({"id": "r", "name": "Y", "genres": [],
                           "images": [{"url": "u160", "width": 160, "height": 160},
                                      {"url": "u640", "width": 640, "height": 640},
                                      {"url": "u320", "width": 320, "height": 320}]})
    assert (artist.image_url, artist.image_md, artist.image_sm) == ("u640", "u320", "u160")


def test_derivacion_spotify():
    big = "https://i.scdn.co/image/ab67616d0000b273" + H
    assert split_scdn(big) == ("ab67616d0000b273", H)
    md, sm = derive_scdn("album", big)
    assert md.endswith("ab67616d00001e02" + H) and sm.endswith("ab67616d00004851" + H)
    md, sm = derive_scdn("artist", "https://i.scdn.co/image/ab6761610000e5eb" + H)
    assert md.endswith("ab67616100005174" + H) and sm.endswith("ab6761610000f178" + H)
    # Prefijo inesperado o URL de otro sitio: no se deriva
    assert derive_scdn("album", "https://i.scdn.co/image/ab67616d00001e02" + H) is None
    assert derive_scdn("album", "https://lastfm.freetls.fastly.net/i/u/300x300/x.jpg") is None


def test_derivacion_lastfm():
    md, sm = derive_lastfm("https://lastfm.freetls.fastly.net/i/u/300x300/abc.jpg")
    assert md.endswith("/i/u/300x300/abc.jpg") and sm.endswith("/i/u/64s/abc.jpg")
    assert derive_lastfm("https://otra.web/abc.jpg") is None
