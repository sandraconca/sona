"""Integración: ListenBrainz como fuente de las escuchas, con Spotify de reserva."""

import json
from datetime import UTC, timedelta

import pytest

from sona_ingest import listenbrainz as lb, recent, spotify_listens as sl
from sona_ingest.db import get_state, set_state
from sona_ingest.jobs import run_incremental

from .test_integration_analytics import URL, db, load  # noqa: F401  (db es una fixture)
from .test_integration_spotify_listens import DUR, FakeClient, _play, _scrobbles, _sync, _track, _ts, base  # noqa: F401

pytestmark = pytest.mark.skipif(not URL, reason="sin TEST_DATABASE_URL")


def _item(start, track, artist="Artista", client="ListenBrainz lastfm importer v2"):
    return {"listened_at": int(start.timestamp()), "recording_msid": f"{track}-{start.timestamp()}",
            "track_metadata": {"artist_name": artist, "track_name": track, "release_name": "Disco",
                               "additional_info": {"submission_client": client}}}


class FakeLB(lb.ListenBrainzClient):
    def __init__(self, *items):
        super().__init__("u")
        self.items = list(items)

    def iter_listens(self, after):
        limit = int(after.timestamp())
        yield from sorted((i for i in self.items if i["listened_at"] > limit), key=lambda i: -i["listened_at"])


@pytest.fixture
def con_spotify(db, base):
    """Situación del 09/12: Last.fm hasta el corte y dos escuchas que añadió Spotify."""
    load(db, [(_ts(base), "Artista", "Uno", "Disco")])
    sl.use_spotify(db)
    _sync(db, _play(base + timedelta(minutes=10), _track("s2", "Dos", "Artista")),
          _play(base + timedelta(minutes=30), _track("s9", "Corta", "Artista")))
    return db


def _lb(base):
    return FakeLB(_item(base, "Uno"),                                        # ya estaba (antes del corte)
                  _item(base + timedelta(minutes=10, seconds=5), "Dos"),      # misma escucha, otra hora
                  _item(base + timedelta(minutes=20), "Tres"))                # la que perdió Spotify


def test_la_simulacion_no_cambia_nada(con_spotify, base):
    db = con_spotify
    before = _scrobbles(db)
    st = lb.switch(db, _lb(base), apply=False)
    assert (st["borradas"], st["cargadas"], st["listenbrainz"]) == (2, 2, 2)
    assert st["nuevas"]["pistas"] == 1 and st["pistas_sin_escuchas"] == ["Artista - Corta"]
    assert _scrobbles(db) == before
    assert get_state(db, "listen_source")["source"] == "spotify"
    with pytest.raises(RuntimeError, match="Falta el fichero"):
        lb.switch(db, _lb(base), apply=True)


def test_el_cambio_sustituye_lo_posterior_al_corte_y_guarda_copia(con_spotify, base, tmp_path):
    db = con_spotify
    path = tmp_path / "copia.json"
    st = lb.switch(db, _lb(base), apply=True, export_to=path)
    assert st["copia"] == 2 and len(json.loads(path.read_text(encoding="utf-8"))["escuchas"]) == 2
    got = _scrobbles(db)
    assert [n for _, _, n in got] == ["Uno", "Dos", "Tres"]
    assert got[1][0] == base + timedelta(minutes=10, seconds=5)            # la hora de Last.fm
    source = get_state(db, "listen_source")
    assert source["source"] == "listenbrainz" and source["user"] == "u"
    assert source["previous"]["source"] == "spotify" and source["since"] == base.astimezone(UTC).isoformat()
    # La captura de Spotify se conserva y se vuelve a emparejar con la escucha de ListenBrainz
    links = dict(db.execute("select spotify_track_id, scrobble_id is not null from spotify_recent_play").fetchall())
    assert links == {"s2": True, "s9": False}
    set_state(db, "backfill", {"completed_at": "2026-10-20T16:00:00+00:00"})
    with pytest.raises(RuntimeError, match="ListenBrainz"):
        run_incremental(db, None)


def test_incremental_repasa_sin_duplicar_y_solo_acepta_lo_de_lastfm(con_spotify, base, tmp_path):
    db = con_spotify
    client = _lb(base)
    lb.switch(db, client, apply=True, export_to=tmp_path / "c.json")
    client.items += [_item(base + timedelta(minutes=40), "Cuatro"),
                     _item(base + timedelta(minutes=45), "Directa", client="Spotify")]
    assert lb.run_listenbrainz_incremental(db, client) == 1
    assert lb.run_listenbrainz_incremental(db, client) == 0
    client.items.append(_item(base + timedelta(minutes=25), "Tardía"))     # scrobble que llega tarde
    assert lb.run_listenbrainz_incremental(db, client) == 1
    assert [n for _, _, n in _scrobbles(db)] == ["Uno", "Dos", "Tres", "Tardía", "Cuatro"]
    state = get_state(db, lb.STATE_KEY)
    assert state["latest_listen_at"] == (base + timedelta(minutes=40)).astimezone(UTC).isoformat()
    assert state["ignored"] == 1
    r = lb.report(db)
    assert r["total"] == 5 and r["errores"] == 0 and sum(n for _, n in r["por_dia"]) == 4


def test_aviso_si_spotify_ve_escuchas_que_listenbrainz_no_trae(db, base):
    load(db, [(_ts(base), "Artista", "Uno", None)])
    set_state(db, "listen_source", {"source": "listenbrainz", "since": base.astimezone(UTC).isoformat(),
                                    "user": "u", "changed_at": base.astimezone(UTC).isoformat()})
    recent.capture(db, FakeClient(*[_play(base + timedelta(minutes=10 * i), _track(f"s{i}", f"c{i}", "Artista"))
                                    for i in (1, 2)]), lambda: None)
    first_end = base + timedelta(minutes=10, seconds=DUR)
    assert not lb.health(db, now=first_end + timedelta(hours=5))["alert"]       # solo 2 escuchas
    recent.capture(db, FakeClient(_play(base + timedelta(minutes=30), _track("s3", "c3", "Artista"))), lambda: None)
    assert not lb.health(db, now=first_end + timedelta(hours=15))["alert"]      # retraso normal de noche
    h = lb.health(db, now=first_end + timedelta(hours=24, minutes=1))
    assert h["alert"] and h["spotify_after"] == 3
    assert get_state(db, lb.HEALTH_KEY)["alert"]
    # En cuanto ListenBrainz trae una escucha posterior, el aviso desaparece
    load(db, [(_ts(base + timedelta(minutes=30)), "Artista", "c3", None)])
    assert not lb.health(db, now=first_end + timedelta(hours=4))["alert"]


def test_un_fallo_de_spotify_no_tumba_la_reserva(db, base):
    load(db, [(_ts(base), "Artista", "Uno", None)])
    h = lb.check_backup(db, lambda _c: (_ for _ in ()).throw(RuntimeError("sin token")))
    assert h["spotify"] == "error: RuntimeError" and h["alert"] is False
