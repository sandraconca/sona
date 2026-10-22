"""Integración (Postgres desechable): macrogénero principal por artista e informe."""

import pytest

from sona_ingest.enrich import Limits, run_lastfm
from sona_ingest.macro import MacroRow, pick_main_macro, rebuild_macros, write_macro_report
from sona_ingest.tags import Exclusions

from .test_integration_enrich import URL, FakeLastfm, conn, q  # noqa: F401  (conn es una fixture)

pytestmark = pytest.mark.skipif(not URL, reason="sin TEST_DATABASE_URL")


def test_macro_principal_e_informe(conn, tmp_path, monkeypatch):
    monkeypatch.setattr("sona_ingest.enrich.load_exclusions", lambda: Exclusions(["seen live"], []))
    monkeypatch.setattr("sona_ingest.enrich.load_synonyms", lambda: {})
    run_lastfm(conn, FakeLastfm(), Limits())

    # "pop" genérico: Varios B (pop 100 → 50, rock 30) sigue en Pop; con "rock" genérico también
    per_macro = rebuild_macros(conn, {"pop": MacroRow("Pop", True), "rock": MacroRow("Rock y punk", True)}, [])
    macro = dict(conn.execute("select a.name, m.macro from artist_macro_genre m join dim_artist a using (artist_key)").fetchall())
    assert macro == {
        "Queen": "Rock y punk",          # rock 100 (genérico → 50) + classic rock 80
        "Varios A": "Pop",
        "Varios B": "Pop",               # pop 100 → 50 frente a rock 30 → 15
        "Desconocido": "Sin género",     # Last.fm no lo encuentra
    }
    assert sum(per_macro.values()) == q(conn, "select count(*) from dim_artist")

    # El SQL decide igual que la función de Python
    rows = conn.execute(
        """
        select a.name, gm.macro, b.weight, gm.generic
          from bridge_artist_genre b join genre_macro gm using (genre_key) join dim_artist a using (artist_key)
         where b.source = 'lastfm'
        """
    ).fetchall()
    for name in ("Queen", "Varios A", "Varios B"):
        assert pick_main_macro([(m, w, g) for n, m, w, g in rows if n == name]) == macro[name]

    # Prioridad manual → Last.fm → Spotify
    desconocido = q(conn, "select artist_key from dim_artist where name = 'Desconocido'")
    genre = conn.execute("insert into dim_genre (name) values ('spanish indie') returning genre_key").fetchone()[0]
    conn.execute("insert into bridge_artist_genre (artist_key, genre_key, source) values (%s, %s, 'spotify')",
                 (desconocido, genre))
    rebuild_macros(conn, {}, [("VARIOS a", "Rock y punk", "a mano")])
    source = dict(conn.execute(
        "select a.name, m.macro || ' / ' || coalesce(m.source, '-') "
        "from artist_macro_genre m join dim_artist a using (artist_key)").fetchall())
    assert source["Varios A"] == "Rock y punk / manual"
    assert source["Desconocido"] == "Indie y alternativa / spotify"    # sin Last.fm → Spotify
    assert source["Varios B"].endswith("/ lastfm")
    rebuild_macros(conn, {"pop": MacroRow("Pop", True), "rock": MacroRow("Rock y punk", True)}, [])

    report = tmp_path / "macrogeneros.md"
    write_macro_report(conn, report)
    text = report.read_text(encoding="utf-8")
    assert "| **Total** | **15** | **100,0 %** |" in text   # cada escucha cuenta una sola vez
    assert "| Queen | 6 | Rock y punk |" in text
