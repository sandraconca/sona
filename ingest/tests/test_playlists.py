"""Playlists «Obsesiones mensuales»: nombres y comprobación de canciones (sin base de datos)."""

from datetime import date

import pytest

from sona_ingest.playlists import (PlaylistIsPublic, Song, check_songs, playlist_description, playlist_name,
                                   replace_items)
from sona_ingest.spotify import SpotifyError, SpotifyFatalError


class FakeSpotify:
    """Spotify de mentira: 'gone' no existe (404), 'blocked' no se puede reproducir en España."""

    def __init__(self):
        self.gets = []

    def get(self, path, **params):
        self.gets.append(path)
        track_id = path.rsplit("/", 1)[1]
        if track_id == "gone":
            raise SpotifyError(404, "no existe")
        if track_id == "boom":
            raise SpotifyError(500, "error del servidor")
        return {"id": track_id, "is_playable": track_id != "blocked"}


def test_nombre_y_descripcion():
    assert playlist_name(date(2026, 10, 1)) == "Sona · Obsesiones de octubre 2026"
    assert playlist_description(date(2026, 10, 1)) == \
        "Tus 30 canciones más escuchadas de octubre de 2026 · creada por Sona"


def test_comprobacion_dice_que_falla_y_por_que():
    songs = [Song(1, 10, "Bien", "A", "ok1"), Song(2, 11, "Sin ID", "B", None),
             Song(3, 12, "Borrada", "C", "gone"), Song(4, 13, "Bloqueada", "D", "blocked")]
    sp = FakeSpotify()
    problems = check_songs(sp, songs)
    assert [(p["rank"], p["reason"]) for p in problems] == [(2, "sin_id"), (3, "no_existe"), (4, "no_disponible")]
    assert len(sp.gets) == 3                       # la que no tiene ID no gasta petición


def test_un_error_de_spotify_no_se_confunde_con_cancion_rechazada():
    with pytest.raises(SpotifyError):
        check_songs(FakeSpotify(), [Song(1, 10, "X", "A", "boom")])


class PlaylistSpotify:
    """Spotify de mentira para el PUT: rechaza con 403 y dice si la playlist es pública."""

    def __init__(self, public, reject=True):
        self.public, self.reject = public, reject

    def send(self, method, path, body, retry=True):
        if self.reject:
            raise SpotifyFatalError(f"Spotify 403 en {path}: Forbidden")
        return {"snapshot_id": "s1"}

    def get(self, path, **params):
        assert params == {"fields": "public"}
        return {"public": self.public}


def test_playlist_publica_sin_permiso_da_un_error_claro():
    with pytest.raises(PlaylistIsPublic):
        replace_items(PlaylistSpotify(public=True), "p1", ["spotify:track:a"])


def test_playlist_privada_rechazada_mantiene_el_error_original():
    with pytest.raises(SpotifyFatalError):
        replace_items(PlaylistSpotify(public=False), "p1", ["spotify:track:a"])
    assert replace_items(PlaylistSpotify(public=True, reject=False), "p1", [])["snapshot_id"] == "s1"
