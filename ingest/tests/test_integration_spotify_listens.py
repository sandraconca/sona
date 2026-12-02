"""Integración: Spotify como fuente de las escuchas (spotify_listens.py)."""

from datetime import UTC, datetime, timedelta

import pytest

from sona_ingest import recent, spotify_listens as sl
from sona_ingest.db import get_state
from sona_ingest.enrich import GET_BUDGET_KEY
from sona_ingest.jobs import run_incremental
from sona_ingest.spotify import SpotifyBlocked

from .test_integration_analytics import MAD, URL, db, load  # noqa: F401  (db es una fixture)

pytestmark = pytest.mark.skipif(not URL, reason="sin TEST_DATABASE_URL")

DUR = 200  # segundos de cada canción de prueba


def _track(track_id, name, artist, album="Disco"):
    return {
        "id": track_id, "name": name, "duration_ms": DUR * 1000, "explicit": False, "type": "track",
        "artists": [{"id": f"ar-{artist}", "name": artist}, {"id": "ar-otro", "name": "Invitada"}],
        "album": {"id": f"al-{album}", "name": album, "album_type": "album",
                  "artists": [{"id": f"ar-{artist}", "name": artist}],
                  "release_date": "2026-01-01", "release_date_precision": "day",
                  "images": [{"url": "https://i.scdn.co/image/x", "width": 640, "height": 640}]},
    }


def _play(start, track):
    """Spotify da la hora del FINAL de la escucha."""
    end = (start + timedelta(seconds=DUR)).astimezone(UTC)
    return {"played_at": end.isoformat().replace("+00:00", "Z"), "context": None, "track": track}


class FakeClient:
    def __init__(self, *plays, tracks=None, error=None):
        self.plays, self.tracks, self.error, self.calls = list(plays), tracks or {}, error, []

    def get(self, path, **params):
        self.calls.append(path)
        if self.error:
            raise self.error
        if path.startswith("/tracks/"):
            return self.tracks[path.rsplit("/", 1)[1]]
        return {"items": self.plays}


@pytest.fixture
def base():
    return (datetime.now(MAD) - timedelta(hours=6)).replace(minute=0, second=0, microsecond=0)


def _ts(dt):
    return dt.strftime("%Y-%m-%d %H:%M")


def _sync(db, *plays, **kw):
    client = FakeClient(*plays, **kw)
    return sl.run_spotify_incremental(db, lambda _c: client), client


def _scrobbles(db):
    return db.execute("select f.played_at_utc, a.name, t.name from fact_scrobble f join dim_track t using (track_key) "
                      "join dim_artist a on a.artist_key = f.artist_key order by 1").fetchall()


def test_solo_entra_lo_posterior_al_corte_y_repetir_no_duplica(db, base):
    load(db, [(_ts(base), "Artista", "Uno", "Disco")])
    assert sl.use_spotify(db) == base
    assert sl.use_spotify(db) == base                      # repetirlo conserva el corte
    plays = [
        _play(base - timedelta(minutes=30), _track("s0", "Anterior", "Artista")),   # antes del corte
        _play(base, _track("s1", "Uno", "Artista")),                                # ya estaba en Last.fm
        _play(base + timedelta(minutes=10), _track("s2", "Dos", "Artista")),
        _play(base + timedelta(minutes=20), _track("s2", "Dos", "Artista")),        # repetida: otra escucha
    ]
    inserted, _ = _sync(db, *plays)
    assert inserted == 2
    got = _scrobbles(db)
    assert [(a, n) for _, a, n in got] == [("Artista", "Uno"), ("Artista", "Dos"), ("Artista", "Dos")]
    assert got[1][0] == base + timedelta(minutes=10)       # hora de INICIO, como Last.fm
    assert _sync(db, *plays)[0] == 0
    assert len(_scrobbles(db)) == 3
    linked = db.execute("select count(*) from spotify_recent_play where scrobble_id is not null").fetchone()[0]
    assert linked == 3                                     # todas menos la anterior al corte
    r = sl.report(db)
    assert r["total"] == 3 and r["sin_cargar"] == 0 and r["errores"] == 0 and sum(n for _, n in r["por_dia"]) == 2


def test_misma_pista_por_nombre_o_por_id_no_se_parte_en_dos(db, base):
    load(db, [(_ts(base - timedelta(hours=1)), "Artista", "Con nombre", "Disco"),
              (_ts(base), "Artista", "Título viejo", "Disco")])
    db.execute("update dim_track set spotify_track_id = 'sv' where name = 'Título viejo'")
    sl.use_spotify(db)
    inserted, _ = _sync(
        db,
        _play(base + timedelta(minutes=10), _track("otro-id", "Con nombre", "Artista")),        # por nombre
        _play(base + timedelta(minutes=20), _track("sv", "Título nuevo", "Artista")),           # por ID
        _play(base + timedelta(minutes=30), _track("sn", "Con nombre - Live", "Artista")),      # versión distinta
    )
    assert inserted == 3
    assert [n for _, _, n in _scrobbles(db)[2:]] == ["Con nombre", "Título viejo", "Con nombre - Live"]
    assert db.execute("select count(*) from dim_track").fetchone()[0] == 3
    assert db.execute("select count(*) from dim_artist").fetchone()[0] == 1                     # la invitada no cuenta


def test_escucha_que_llega_tarde_se_recoge(db, base):
    load(db, [(_ts(base), "Artista", "Uno", None)])
    sl.use_spotify(db)
    late = _play(base + timedelta(minutes=10), _track("s2", "Tardía", "Artista"))
    newer = _play(base + timedelta(minutes=40), _track("s3", "Reciente", "Artista"))
    assert _sync(db, newer)[0] == 1
    assert _sync(db, newer, late)[0] == 1
    assert [n for _, _, n in _scrobbles(db)] == ["Uno", "Tardía", "Reciente"]


def test_escucha_que_ya_no_viene_en_la_respuesta_se_completa_con_una_peticion(db, base):
    load(db, [(_ts(base), "Artista", "Uno", None)])
    sl.use_spotify(db)
    # La capturó el enriquecimiento; en la sincronización ya no está entre las 50
    recent.capture(db, FakeClient(_play(base + timedelta(minutes=10), _track("s2", "Dos", "Artista"))), lambda: None)
    inserted, client = _sync(db, tracks={"s2": _track("s2", "Dos", "Artista")})
    assert inserted == 1 and client.calls == ["/me/player/recently-played", "/tracks/s2"]


def test_hueco_solo_si_las_50_son_nuevas(db, base):
    fifty = [_play(base + timedelta(minutes=4 * i), _track(f"s{i}", f"c{i}", "Artista")) for i in range(50)]
    recent.capture(db, FakeClient(*fifty), lambda: None)
    recent.capture(db, FakeClient(*fifty), lambda: None)
    assert [r[0] for r in db.execute("select full_page from spotify_recent_run order by run_at")] == [True, False]


def test_fallos_quedan_registrados_y_no_cargan_nada(db, base):
    load(db, [(_ts(base), "Artista", "Uno", None)])
    with pytest.raises(RuntimeError):                      # sin activar la fuente
        _sync(db)
    sl.use_spotify(db)
    until = datetime.now(UTC) + timedelta(hours=2)
    with pytest.raises(SpotifyBlocked):
        _sync(db, error=SpotifyBlocked(until, 7200, "/me/player/recently-played"))
    assert len(_scrobbles(db)) == 1
    assert db.execute("select status from ingest_run order by run_id desc limit 1").fetchone()[0] == "error"
    assert get_state(db, GET_BUDGET_KEY)["used"] > 500     # no insiste hasta que acabe la ventana


def test_la_calibracion_no_se_confirma_a_si_misma(db, base):
    load(db, [(_ts(base), "Artista", "Uno", None)])
    sl.use_spotify(db)
    _sync(db, _play(base + timedelta(minutes=10), _track("s2", "Dos", "Artista")))
    assert recent.calibrate(db)["n"] == 0                  # la única escucha es posterior al corte


def test_el_incremental_de_lastfm_queda_desactivado(db, base):
    load(db, [(_ts(base), "Artista", "Uno", None)])
    db.execute("insert into ingest_state (key, value) values ('backfill', '{\"completed_at\": \"2026-10-20T16:00:00+00:00\"}') "
               "on conflict (key) do update set value = excluded.value")
    sl.use_spotify(db)
    with pytest.raises(RuntimeError, match="Spotify"):
        run_incremental(db, None)
