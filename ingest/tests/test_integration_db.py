"""Test de integración: migración + carga + backfill + incremental en un
Postgres real y DESECHABLE.

Solo se ejecuta si existe la variable TEST_DATABASE_URL (en GitHub Actions
la pone el workflow de tests, con un Postgres temporal). Nunca apuntes
TEST_DATABASE_URL a Supabase: el test borra y recrea todo el esquema.
"""

import os
from datetime import UTC, datetime, timedelta

import pytest

from sona_ingest.db import connect, get_state, ingest_lock, migrate
from sona_ingest.jobs import check_counts, run_backfill, run_incremental
from sona_ingest.lastfm import RecentTracksPage, Scrobble, UserInfo
from sona_ingest.load import load_scrobbles

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="sin TEST_DATABASE_URL")


@pytest.fixture
def conn():
    with connect(URL) as c:
        c.execute("drop schema if exists analytics cascade; drop schema public cascade; create schema public")
        migrate(c)
        yield c


def s(ts, artist="Queen", track="Bohemian Rhapsody", album="A Night at the Opera", image=None):
    return Scrobble(ts, artist, None, track, None, album, None, image)


T0 = datetime(2024, 1, 15, 12, 0, tzinfo=UTC)


def test_migrate_es_idempotente(conn):
    assert migrate(conn) == []  # segunda vez: nada pendiente
    rls = conn.execute(
        "select count(*) from pg_class c join pg_namespace n on n.oid = c.relnamespace "
        "where n.nspname = 'public' and c.relkind = 'r' and not c.relrowsecurity"
    ).fetchone()[0]
    assert rls == 0  # todas las tablas con RLS


def test_carga_idempotente_y_dimensiones(conn):
    lote = [
        s(T0),
        s(T0 + timedelta(minutes=6), artist="QUEEN ", track="bohemian rhapsody", image="https://x/1.jpg"),
        s(T0 + timedelta(minutes=12), track="Bohemian Rhapsody - Remastered 2011"),
        s(T0 + timedelta(minutes=18), artist="Rosalía", track="DESPECHÁ", album=None),
    ]
    with conn.transaction():
        assert load_scrobbles(conn, lote) == 4
    with conn.transaction():
        assert load_scrobbles(conn, lote) == 0  # reejecutar no duplica

    q = lambda sql: conn.execute(sql).fetchone()[0]
    assert q("select count(*) from fact_scrobble") == 4
    assert q("select count(*) from dim_artist") == 2            # "QUEEN " = "Queen"
    assert q("select count(*) from dim_track") == 3             # la remaster es otra pista
    assert q("select count(*) from dim_album") == 1
    assert q("select cover_url from dim_album") == "https://x/1.jpg"  # se completa la portada
    assert q("select name_match from dim_track where name like '%Remastered%'") == "bohemian rhapsody"
    assert q("select count(*) from fact_scrobble where album_key is null") == 1


class FakeClient:
    """Imita LastfmClient con una lista de scrobbles en memoria."""

    def __init__(self, scrobbles, fail_after_calls=None):
        self.scrobbles = scrobbles
        self.calls = 0
        self.fail_after_calls = fail_after_calls

    def user_info(self):
        return UserInfo(registered_at=min(x.played_at_utc for x in self.scrobbles), playcount=len(self.scrobbles))

    def oldest_scrobble_at(self):
        return min(x.played_at_utc for x in self.scrobbles)

    def iter_recent_tracks(self, from_ts, to_ts):
        self.calls += 1
        if self.fail_after_calls is not None and self.calls > self.fail_after_calls:
            raise RuntimeError("corte simulado")
        hits = [x for x in self.scrobbles if from_ts < x.played_at_utc.timestamp() <= to_ts]
        yield RecentTracksPage(sorted(hits, key=lambda x: x.played_at_utc, reverse=True), 1, 1, len(hits))


def test_backfill_reanudable_e_incremental(conn):
    now = datetime.now(UTC)
    # Un scrobble al mes durante 6 meses, uno justo en el borde de mes y uno reciente.
    historial = [s(now - timedelta(days=30 * k), track=f"Pista {k}") for k in range(1, 7)]
    borde = (now - timedelta(days=60)).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    historial.append(s(borde, track="Borde de mes"))

    # 1) Se corta a mitad.
    with pytest.raises(RuntimeError):
        run_backfill(conn, FakeClient(historial, fail_after_calls=3))
    parcial = conn.execute("select count(*) from fact_scrobble").fetchone()[0]
    assert get_state(conn, "backfill")["completed_at"] is None
    status = conn.execute("select status from ingest_run order by run_id desc limit 1").fetchone()[0]
    assert status == "error"

    # 2) Se relanza y termina sin duplicar.
    assert run_backfill(conn, FakeClient(historial)) is True
    total = conn.execute("select count(*) from fact_scrobble").fetchone()[0]
    assert total == len(historial) and total >= parcial

    # 3) El incremental recoge lo nuevo (y lo de las últimas 48 h no se duplica).
    nuevo = s(datetime.now(UTC).replace(microsecond=0), track="Recién escuchada")
    client = FakeClient(historial + [nuevo])
    assert run_incremental(conn, client) == 1
    assert run_incremental(conn, client) == 0
    assert check_counts(conn, client).difference == 0


def test_incremental_no_hace_nada_sin_backfill(conn):
    assert run_incremental(conn, FakeClient([s(T0)])) == 0


def test_bloqueo_de_ingesta(conn):
    with connect(URL) as other:
        with ingest_lock(conn) as got:
            assert got
            with ingest_lock(other) as got_other:
                assert not got_other
