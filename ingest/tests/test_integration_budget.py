"""Integración (Postgres desechable): presupuesto de búsquedas compartido,
orden de la cola, segunda búsqueda de dúos y CSV de correcciones.

Reutiliza la base de pruebas y los clientes falsos de test_integration_enrich.
"""

from datetime import UTC, datetime, timedelta

import pytest

from sona_ingest.db import get_state, set_state
from sona_ingest.enrich import (
    GET_BUDGET_KEY,
    GET_DAILY_LIMIT,
    SEARCH_BUDGET_KEY,
    SEARCH_DAILY_LIMIT,
    SEARCH_RESERVE,
    SPOTIFY_BLOCK_KEY,
    Limits,
    load_corrections,
    run_spotify,
    search_budget_status,
    sync_tasks,
)
from sona_ingest.lastfm import Scrobble
from sona_ingest.load import load_scrobbles
from sona_ingest.spotify import SpArtist, SpotifyBlocked

from .test_integration_enrich import URL, T0, FakeSpotify, conn, q, sp_track  # noqa: F401  (conn es una fixture)

pytestmark = pytest.mark.skipif(not URL, reason="sin TEST_DATABASE_URL")


def add_scrobbles(c, items):
    with c.transaction():
        load_scrobbles(c, [Scrobble(ts, artist, None, track, None, album, None, None)
                           for ts, artist, track, album in items])


def set_budget_used(c, used):
    set_state(c, SEARCH_BUDGET_KEY, {"window_start": datetime.now(UTC).isoformat(), "used": used})


def test_presupuesto_compartido_y_reserva(conn):
    now = datetime.now(UTC).replace(microsecond=0)
    add_scrobbles(conn, [(now - timedelta(days=1), "Nueva", "Recién salida", None)])
    set_budget_used(conn, SEARCH_DAILY_LIMIT - SEARCH_RESERVE)  # solo queda la reserva

    fake = FakeSpotify()
    run_spotify(conn, lambda: fake, Limits(max_requests=100))
    # Solo se busca la pista reciente (usa la reserva); lo demás espera
    assert fake.searched == ["recien salida"]
    assert search_budget_status(conn)[0] == SEARCH_DAILY_LIMIT - SEARCH_RESERVE + 1


def test_ventana_caducada_se_reinicia(conn):
    set_state(conn, SEARCH_BUDGET_KEY, {"window_start": (datetime.now(UTC) - timedelta(hours=25)).isoformat(),
                                        "used": SEARCH_DAILY_LIMIT})
    fake = FakeSpotify()
    run_spotify(conn, lambda: fake, Limits(max_requests=100, max_searches=1))
    assert len(fake.searched) == 1
    assert search_budget_status(conn)[0] == 1


def test_limite_de_busquedas_por_ejecucion(conn):
    fake = FakeSpotify()
    c = run_spotify(conn, lambda: fake, Limits(max_requests=100, max_searches=2))
    assert len(fake.searched) == 2 and c["searches"] == 2
    assert search_budget_status(conn)[0] == 2  # queda apuntado para la siguiente ejecución


def test_429_en_busqueda_no_para_los_artistas_por_id(conn):
    class SearchQuota(FakeSpotify):
        def search_tracks(self, track_query, artist_query):
            if self.searched:
                raise SpotifyBlocked(datetime.now(UTC) + timedelta(hours=20), 72000, "/search", "QUOTA_EXCEEDED")
            return super().search_tracks(track_query, artist_query)

    fake = SearchQuota()
    run_spotify(conn, lambda: fake, Limits(max_requests=100))
    assert fake.searched == ["bohemian rhapsody"]
    # Sin bloqueo global y con el presupuesto sincronizado como agotado…
    assert get_state(conn, SPOTIFY_BLOCK_KEY) is None
    assert search_budget_status(conn)[0] == SEARCH_DAILY_LIMIT
    # …y el artista cuyo ID llegó con la pista sí se ha completado (GET /artists)
    assert q(conn, "select image_url from dim_artist where name = 'Queen'") == "img-sp-Queen"


def test_cola_larga_primero_una_pista_por_artista_sin_id(conn):
    base = T0 + timedelta(days=30)
    add_scrobbles(conn, [
        (base + timedelta(minutes=1), "Solista", "Tema 1", None),
        (base + timedelta(minutes=2), "Solista", "Tema 2", None),
        (base + timedelta(minutes=3), "Otra", "Tema X", None),
    ])
    fake = FakeSpotify()
    run_spotify(conn, lambda: fake, Limits(max_requests=100))
    tail = [s for s in fake.searched if s.startswith("tema")]
    # Primero una de cada artista sin ID (la más reciente); "Tema 1" va al final
    assert set(tail[:2]) == {"tema 2", "tema x"}
    assert tail[2:] == ["tema 1"]
    assert fake.searched.index("cola larga") > fake.searched.index("tema x")


def test_segunda_busqueda_para_duos(conn):
    add_scrobbles(conn, [(T0 + timedelta(days=40, minutes=m), "Hamilton Leithauser + Rostam", "A 1000 Times", None)
                         for m in (1, 2)])
    key = ("a 1000 times", "hamilton leithauser")
    FakeSpotify.CATALOG[key] = [sp_track("t-duo", "A 1000 Times", "Hamilton Leithauser", "I Had A Dream")]
    try:
        fake = FakeSpotify()
        c = run_spotify(conn, lambda: fake, Limits(max_requests=100))
    finally:
        del FakeSpotify.CATALOG[key]
    assert q(conn, "select spotify_track_id from dim_track where name = 'A 1000 Times'") == "t-duo"
    assert c["duo_searches"] >= 1
    # Al dúo NO se le asigna el ID de su primer artista
    assert q(conn, "select spotify_artist_id from dim_artist where name like 'Hamilton%%'") is None


def _with_ids(conn):
    """Queen y su pista con ID (como si vinieran del historial)."""
    sync_tasks(conn)
    conn.execute("update dim_track set spotify_track_id = 't-br', spotify_id_source = 'history' "
                 "where name like 'Bohemian%%'")
    conn.execute("update dim_artist set spotify_artist_id = 'sp-Queen' where name = 'Queen'")


def test_busqueda_validada_por_id_y_respaldo_get(conn):
    _with_ids(conn)

    class Validating(FakeSpotify):
        def search_artists(self, artist_query):
            self._count()
            # Un homónimo con OTRO ID: nunca se acepta por nombre → GET
            return [SpArtist("otro-id", "Queen", "img-falsa", [])]

        def track(self, track_id):
            raise AssertionError("la pista se encontró por búsqueda validada: no hace falta GET")

    fake = Validating()
    c = run_spotify(conn, lambda: fake, Limits(max_requests=100))
    # Ningún artista se acepta por la búsqueda (el homónimo trae otro ID): todos van por GET
    with_id = q(conn, "select count(*) from dim_artist where spotify_artist_id is not null")
    assert c["search_hits"] >= 1 and c["artist_gets"] == with_id
    assert q(conn, "select image_url from dim_artist where name = 'Queen'") == "img-sp-Queen"   # del GET, no del homónimo


def test_artistas_sin_id_nunca_por_nombre(conn):
    sync_tasks(conn)

    class NoTracks(FakeSpotify):
        CATALOG = {}

        def search_artists(self, artist_query):
            raise AssertionError("no se busca un artista sin ID")

    run_spotify(conn, lambda: NoTracks(), Limits(max_requests=100))
    assert q(conn, "select count(*) from dim_artist where spotify_artist_id is not null") == 0
    assert q(conn, "select count(*) from enrichment_task where entity_type = 'artist' and source = 'spotify' "
                   "and status = 'pending'") == q(conn, "select count(*) from dim_artist")


def test_429_de_get_no_frena_las_busquedas(conn):
    _with_ids(conn)

    class GetQuota(FakeSpotify):
        def search_artists(self, artist_query):
            self._count()
            return []                     # obliga a ir por GET

        def artist(self, artist_id):
            raise SpotifyBlocked(datetime.now(UTC) + timedelta(hours=5), 18000, "/artists/" + artist_id, "QUOTA_EXCEEDED")

    fake = GetQuota()
    run_spotify(conn, lambda: fake, Limits(max_requests=100))
    assert get_state(conn, SPOTIFY_BLOCK_KEY) is None                       # sin bloqueo global
    assert get_state(conn, GET_BUDGET_KEY)["used"] == GET_DAILY_LIMIT        # GET agotados
    assert "cancion a" in fake.searched                                      # las búsquedas siguieron


def test_correcciones_csv(conn, tmp_path):
    sync_tasks(conn)
    csv_file = tmp_path / "correcciones.csv"
    csv_file.write_text(
        "# comentario\n"
        "tipo,artista,pista,spotify_id,omitir,nota\n"
        "pista,DESCONOCIDO,rareza,,sí,bootleg\n"
        "artista,Queen,,sp-queen-ok,,\n"
        "pista,Nadie,Nada,abc,,\n",
        encoding="utf-8",
    )
    r = load_corrections(conn, csv_file)
    assert r.loaded == 2 and len(r.unresolved) == 1
    assert q(conn, "select count(*) from name_correction where skip") == 1

    # Quitar una fila del CSV la quita de la tabla y devuelve la entidad a la cola
    key = q(conn, "select track_key from dim_track where name = 'Rareza'")
    conn.execute("update enrichment_task set status = 'skipped' where entity_type = 'track' and entity_key = %s", (key,))
    csv_file.write_text("tipo,artista,pista,spotify_id,omitir,nota\nartista,Queen,,sp-queen-ok,,\n", encoding="utf-8")
    load_corrections(conn, csv_file)
    assert q(conn, "select count(*) from name_correction") == 1
    assert q(conn, "select status from enrichment_task where entity_type = 'track' and entity_key = %s", key) == "pending"
