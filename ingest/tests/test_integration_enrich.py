"""Test de integración del enriquecimiento en un Postgres DESECHABLE.

Igual que test_integration_db.py: solo corre con TEST_DATABASE_URL (en CI).
Spotify y Last.fm se sustituyen por clientes falsos en memoria.
"""

import os
from datetime import UTC, datetime, timedelta

import pytest

from sona_ingest.db import connect, get_state, migrate
from sona_ingest.enrich import SPOTIFY_BLOCK_KEY, Limits, run_lastfm, run_spotify
from sona_ingest.lastfm import LastfmError, Scrobble
from sona_ingest.load import load_scrobbles
from sona_ingest.spotify import SpAlbum, SpArtist, SpArtistRef, SpotifyBlocked, SpTrack
from sona_ingest.tags import Exclusions, write_genres_report

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="sin TEST_DATABASE_URL")

T0 = datetime(2024, 3, 1, 12, 0, tzinfo=UTC)


@pytest.fixture
def conn():
    with connect(URL) as c:
        c.execute("drop schema if exists analytics cascade; drop schema public cascade; create schema public")
        migrate(c)
        scrobbles = []
        minute = 0

        def add(artist, track, album, times):
            nonlocal minute
            for _ in range(times):
                minute += 5
                scrobbles.append(Scrobble(T0 + timedelta(minutes=minute), artist, None, track, None, album, None, None))

        add("Queen", "Bohemian Rhapsody - Remastered 2011", "A Night at the Opera (2011 Remaster)", 5)
        add("Varios A", "Canción A", "Recopilatorio Verano", 3)
        add("Varios B", "Canción B", "Recopilatorio Verano", 2)
        add("Desconocido", "Rareza", None, 4)
        add("Queen", "Cola Larga", None, 1)
        with c.transaction():
            load_scrobbles(c, scrobbles)
        yield c


def sp_track(id_, name, artist, album, album_type="album", album_artists=None):
    refs = [SpArtistRef(f"sp-{artist}", artist)]
    album_refs = [SpArtistRef(f"sp-{a}", a) for a in (album_artists or [artist])]
    return SpTrack(id_, name, 210000, False, refs,
                   SpAlbum(f"alb-{album}", album, album_type, album_refs, None, "year", f"cover-{album}", 12))


class FakeSpotify:
    CATALOG = {
        ("bohemian rhapsody", "queen"): [sp_track("t-br", "Bohemian Rhapsody - Remastered 2011", "Queen",
                                                  "A Night At The Opera (2011 Remaster)")],
        ("cancion a", "varios a"): [sp_track("t-a", "Canción A", "Varios A", "Recopilatorio Verano",
                                             "compilation", ["Various Artists"])],
        ("cancion b", "varios b"): [sp_track("t-b", "Canción B", "Varios B", "Recopilatorio Verano",
                                             "compilation", ["Various Artists"])],
        ("cola larga", "queen"): [sp_track("t-cl", "Cola Larga", "Queen", "Single")],
    }

    def __init__(self, block_after=None):
        self.requests_made = 0
        self.search_requests = 0
        self.first_search_at = None
        self.searched = []
        self.block_after = block_after

    def _count(self):
        self.requests_made += 1
        if self.block_after is not None and self.requests_made > self.block_after:
            raise SpotifyBlocked(datetime.now(UTC) + timedelta(hours=3), 10800)

    def get(self, path, **params):
        # recently-played (paso 0 de run_spotify): sin escuchas en estos tests,
        # y sin contar como petición para no alterar lo que miden
        assert path == "/me/player/recently-played"
        return {"items": []}

    def search_tracks(self, track_match, artist_match):
        self._count()
        self.searched.append(track_match)
        return self.CATALOG.get((track_match, artist_match), [])

    def search_artists(self, artist_match):
        self._count()
        return []

    def artist(self, artist_id):
        self._count()
        return SpArtist(artist_id, artist_id, f"img-{artist_id}", ["Rock"])

    def track(self, track_id):
        self._count()
        raise AssertionError("no se usa en este test")


def q(conn, sql, *params):
    return conn.execute(sql, params).fetchone()[0]


def test_prioridad_y_presupuesto(conn):
    fake = FakeSpotify()
    run_spotify(conn, lambda: fake, Limits(max_requests=3))

    assert fake.requests_made == 3
    # Primero las pistas con más escuchas; la de 1 escucha (cola larga) al final
    assert fake.searched[0] == "bohemian rhapsody"
    assert "cola larga" not in fake.searched


def test_enriquece_pistas_albumes_y_artistas(conn):
    run_spotify(conn, lambda: FakeSpotify(), Limits(max_requests=100))

    assert q(conn, "select spotify_track_id from dim_track where name like 'Bohemian%%'") == "t-br"
    assert q(conn, "select duration_ms from dim_track where name like 'Bohemian%%'") == 210000
    # Álbum: Spotify pone "At The" y Last.fm "at the": coinciden al normalizar
    assert q(conn, "select cover_url from dim_album where name like 'A Night%%'") == "cover-A Night At The Opera (2011 Remaster)"
    # Recopilatorio partido en dos por Last.fm → mismo spotify_album_id en ambos trozos
    assert q(conn, "select count(distinct album_key) from dim_album where spotify_album_id = 'alb-Recopilatorio Verano'") == 2
    assert q(conn, "select album_artist_name from dim_album where name = 'Recopilatorio Verano' limit 1") == "Various Artists"
    assert q(conn, "select album_type from dim_album where name = 'Recopilatorio Verano' limit 1") == "compilation"
    # Artista: ID desde la pista, imagen y género desde /artists/{id}
    assert q(conn, "select image_url from dim_artist where name = 'Queen'") == "img-sp-Queen"
    assert q(conn, "select count(*) from bridge_artist_genre where source = 'spotify'") >= 1
    # Sin coincidencia
    assert q(conn, "select status from enrichment_task t join dim_track d on d.track_key = t.entity_key "
                   "where t.entity_type = 'track' and d.name = 'Rareza'") == "not_found"
    # Caché: una segunda ejecución no vuelve a pedir lo ya hecho
    again = FakeSpotify()
    run_spotify(conn, lambda: again, Limits(max_requests=100))
    assert again.searched == []


def test_bloqueo_por_cuota(conn):
    run_spotify(conn, lambda: FakeSpotify(block_after=1), Limits(max_requests=100))
    assert get_state(conn, SPOTIFY_BLOCK_KEY)["retry_after_s"] == 10800
    from sona_ingest.enrich import SPOTIFY_QUOTA_KEY
    [obs] = get_state(conn, SPOTIFY_QUOTA_KEY)["observaciones"]
    assert obs["retry_after_s"] == 10800 and obs["peticiones_hasta_429"] == 2

    # Mientras dure el bloqueo, ni siquiera se crea el cliente
    def no_debe_llamarse():
        raise AssertionError("se llamó a Spotify estando bloqueado")
    assert run_spotify(conn, no_debe_llamarse, Limits(max_requests=100))["requests"] == 0


def test_correccion_manual_skip(conn, tmp_path, monkeypatch):
    key = q(conn, "select track_key from dim_track where name = 'Rareza'")
    csv_file = tmp_path / "correcciones.csv"
    csv_file.write_text("tipo,artista,pista,spotify_id,omitir,nota\npista,Desconocido,Rareza,,sí,\n", encoding="utf-8")
    monkeypatch.setattr("sona_ingest.enrich.CORRECTIONS_FILE", csv_file)
    fake = FakeSpotify()
    run_spotify(conn, lambda: fake, Limits(max_requests=100))
    assert "rareza" not in fake.searched
    assert q(conn, "select status from enrichment_task where entity_type = 'track' and entity_key = %s", key) == "skipped"


class FakeLastfm:
    TAGS = {
        "Queen": [("rock", 100), ("classic rock", 80), ("seen live", 60), ("queen", 40), ("1975", 20), ("british", 15), ("glam", 5)],
        "Varios A": [("pop", 100)],
        "Varios B": [("pop", 100), ("rock", 30)],
    }

    def artist_top_tags(self, name):
        if name == "Desconocido":
            raise LastfmError(6, "The artist you supplied could not be found")
        return self.TAGS.get(name, [])

    def artist_stats(self, name):
        return 1000, 25000


def test_tags_generos_e_informe(conn, tmp_path, monkeypatch):
    excl = Exclusions(exact=["seen live", "british"], regex=["^[0-9]{4}$"])
    monkeypatch.setattr("sona_ingest.enrich.load_exclusions", lambda: excl)
    monkeypatch.setattr("sona_ingest.enrich.load_synonyms", lambda: {})

    counters = run_lastfm(conn, FakeLastfm(), Limits())
    assert counters == {"done": 3, "not_found": 1, "error": 0}

    queen_genres = {r[0] for r in conn.execute(
        "select g.name from bridge_artist_genre b join dim_genre g using (genre_key) "
        "join dim_artist a using (artist_key) where a.name = 'Queen' and b.source = 'lastfm'")}
    # Fuera: excluidos, año, el propio nombre del artista y el de peso < 10
    assert queen_genres == {"rock", "classic rock"}
    # En bruto se guardan todos los de peso ≥ 10 (para poder cambiar la lista sin volver a llamar)
    assert q(conn, "select count(*) from lastfm_artist_tag t join dim_artist a using (artist_key) where a.name = 'Queen'") == 6
    assert q(conn, "select lastfm_listeners from dim_artist where name = 'Queen'") == 1000

    report = tmp_path / "tags.md"
    assert write_genres_report(conn, report, excl, {}) > 0
    text = report.read_text(encoding="utf-8")
    assert "| rock |" in text and "seen live" not in text
    # Ordenado por escuchas: rock (Queen 6 + Varios B 2 = 8) antes que pop (Varios A 3 + Varios B 2 = 5)
    assert text.index("| rock |") < text.index("| pop |")


def test_error_fatal_para_sin_marcar_tareas(conn):
    from sona_ingest.spotify import SpotifyFatalError

    class Fatal(FakeSpotify):
        def search_tracks(self, track_match, artist_match):
            self._count()
            raise SpotifyFatalError("Spotify 403 en /search: Insufficient client scope")

    fake = Fatal()
    with pytest.raises(SpotifyFatalError):
        run_spotify(conn, lambda: fake, Limits(max_requests=100))
    assert fake.requests_made == 1  # se para a la primera
    assert q(conn, "select count(*) from enrichment_task where status = 'error'") == 0


def test_spotify_y_lastfm_a_la_vez_no_se_bloquean(conn, monkeypatch):
    """Dos conexiones y dos hilos, como dos terminales. Last.fm recalcula
    géneros mientras Spotify escribe los suyos (lock de géneros compartido)."""
    import threading

    monkeypatch.setattr("sona_ingest.enrich.load_exclusions", lambda: Exclusions([], []))
    errors, results = [], {}

    class SlowLastfm(FakeLastfm):
        def artist_top_tags(self, name):
            threading.Event().wait(0.05)
            return super().artist_top_tags(name)

    def worker(name, fn):
        try:
            with connect(URL) as c2:
                results[name] = fn(c2)
        except Exception as exc:  # noqa: BLE001
            errors.append((name, exc))

    threads = [
        threading.Thread(target=worker, args=("spotify", lambda c2: run_spotify(c2, lambda: FakeSpotify(), Limits(max_requests=100)))),
        threading.Thread(target=worker, args=("lastfm", lambda c2: run_lastfm(c2, SlowLastfm(), Limits()))),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert not any(t.is_alive() for t in threads), "algún hilo se ha quedado bloqueado"
    assert errors == []
    assert results["spotify"]["done"] > 0 and results["lastfm"]["done"] == 3
    assert q(conn, "select count(distinct source) from bridge_artist_genre") == 2


def test_pausa_manual_y_bloqueo_tras_403(conn):
    from sona_ingest.db import set_state
    from sona_ingest.enrich import SPOTIFY_PAUSE_KEY, spotify_blocked_until
    from sona_ingest.spotify import SpotifyFatalError

    set_state(conn, SPOTIFY_PAUSE_KEY, {"reason": "prueba"})
    def no_debe_llamarse():
        raise AssertionError("se llamó a Spotify estando en pausa")
    assert run_spotify(conn, no_debe_llamarse, Limits(max_requests=100))["requests"] == 0
    conn.execute("delete from ingest_state where key = %s", (SPOTIFY_PAUSE_KEY,))

    class Fatal(FakeSpotify):
        def search_tracks(self, track_match, artist_match):
            self._count()
            raise SpotifyFatalError("403")
    with pytest.raises(SpotifyFatalError):
        run_spotify(conn, lambda: Fatal(), Limits(max_requests=100))
    assert spotify_blocked_until(conn) is not None  # el cron no repetirá el 403 cada hora
