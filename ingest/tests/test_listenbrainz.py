"""Lector de ListenBrainz: parseo, filtro del importador de Last.fm y paginación."""

from datetime import UTC, datetime

import pytest

from sona_ingest import listenbrainz as lb

LASTFM = "ListenBrainz lastfm importer v2"


def item(ts, artist="Artista", track="Canción", release="Disco", client=LASTFM, msid=None, **info):
    return {"listened_at": ts, "recording_msid": msid or f"m{ts}",
            "track_metadata": {"artist_name": artist, "track_name": track, "release_name": release,
                               "additional_info": {"submission_client": client, **info}}}


def test_parseo_con_los_mbid_de_lastfm():
    s = lb.parse_listen(item(1796809882, lastfm_artist_mbid="a1", lastfm_track_mbid="t1",
                             lastfm_release_mbid="r1"))
    assert s.played_at_utc == datetime.fromtimestamp(1796809882, UTC)
    assert (s.artist_name, s.track_name, s.album_name) == ("Artista", "Canción", "Disco")
    assert (s.artist_mbid, s.track_mbid, s.album_mbid, s.image_url) == ("a1", "t1", "r1", None)


def test_parseo_sin_album_y_escuchas_invalidas():
    assert lb.parse_listen(item(1, release="  ")).album_name is None
    assert lb.parse_listen(item(1, artist="")) is None
    assert lb.parse_listen(item(None)) is None


def test_solo_cuenta_lo_importado_de_lastfm():
    assert lb.is_from_lastfm(item(1))
    assert not lb.is_from_lastfm(item(1, client="Spotify"))
    assert not lb.is_from_lastfm({"listened_at": 1, "track_metadata": {}})


class Resp:
    def __init__(self, status, payload=None, headers=None):
        self.status_code, self.payload, self.headers = status, payload, headers or {}

    def json(self):
        return self.payload


class Session:
    """Simula la API: escuchas ordenadas de la más reciente a la más antigua y
    ``max_ts`` exclusivo. ``fail`` son respuestas que se dan antes de las buenas."""

    def __init__(self, listens, page=None, fail=()):
        self.listens = sorted(listens, key=lambda x: -x["listened_at"])
        self.page, self.fail, self.calls, self.headers = page, list(fail), [], {}

    def get(self, url, params, timeout):
        self.calls.append(dict(params))
        if self.fail:
            return self.fail.pop(0)
        rows = [x for x in self.listens if "max_ts" not in params or x["listened_at"] < params["max_ts"]]
        return Resp(200, {"payload": {"listens": rows[: self.page or params["count"]]}})


def client(session, monkeypatch=None, page=None):
    if page and monkeypatch:
        monkeypatch.setattr(lb, "PAGE", page)
    return lb.ListenBrainzClient("u", session=session, sleep=lambda _s: None)


def test_pagina_hacia_atras_sin_perder_escuchas_del_mismo_segundo(monkeypatch):
    # 5 escuchas; dos comparten el segundo 30, que cae en el borde de la página de 3
    listens = [item(50), item(40), item(30, msid="x"), item(30, msid="y"), item(20), item(10)]
    s = Session(listens)
    got = list(client(s, monkeypatch, page=3).iter_listens(datetime.fromtimestamp(15, UTC)))
    assert sorted((x["listened_at"], x["recording_msid"]) for x in got) == \
        [(20, "m20"), (30, "x"), (30, "y"), (40, "m40"), (50, "m50")]
    assert s.calls[1]["max_ts"] == 31   # la segunda página repite el segundo del borde


def test_fetch_filtra_y_ordena():
    s = Session([item(30), item(20, client="Spotify"), item(10), item(5)])
    scrobbles, ignored = lb.fetch_scrobbles(client(s), datetime.fromtimestamp(5, UTC))
    assert [x.played_at_utc.timestamp() for x in scrobbles] == [10, 30] and ignored == 1


def test_reintenta_el_limite_de_peticiones_y_los_fallos_del_servidor():
    s = Session([item(10)], fail=[Resp(429, headers={"X-RateLimit-Reset-In": "2"}), Resp(503)])
    assert len(list(client(s).iter_listens(datetime.fromtimestamp(0, UTC)))) == 1
    assert len(s.calls) == 3


def test_error_definitivo():
    with pytest.raises(lb.ListenBrainzError, match="404"):
        list(client(Session([], fail=[Resp(404)])).iter_listens(datetime.fromtimestamp(0, UTC)))
    with pytest.raises(lb.ListenBrainzError, match="reintentos"):
        list(client(Session([], fail=[Resp(500)] * 5)).iter_listens(datetime.fromtimestamp(0, UTC)))
