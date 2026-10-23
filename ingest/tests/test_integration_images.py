"""Integración: verificación del patrón de URLs y derivación de tamaños."""

import pytest

from sona_ingest.images import MIN_SAMPLES, derive_image_sizes

from .test_integration_analytics import URL, db, load  # noqa: F401  (db es una fixture)

pytestmark = pytest.mark.skipif(not URL, reason="sin TEST_DATABASE_URL")
S = "https://i.scdn.co/image/"


def _albums(db, n):
    load(db, [(f"2026-10-20 {10 + i // 60:02d}:{i % 60:02d}", f"Art{i}", f"t{i}", f"Disco {i}") for i in range(n)])


def test_deriva_solo_si_el_patron_se_verifica(db):
    _albums(db, MIN_SAMPLES + 3)
    keys = [r[0] for r in db.execute("select album_key from dim_album order by album_key").fetchall()]
    # MIN_SAMPLES álbumes con los tres tamaños (como los da la API) …
    for i, k in enumerate(keys[:MIN_SAMPLES]):
        h = f"{i:024d}"
        db.execute("update dim_album set cover_url = %s, cover_url_md = %s, cover_url_sm = %s where album_key = %s",
                   (S + "ab67616d0000b273" + h, S + "ab67616d00001e02" + h, S + "ab67616d00004851" + h, k))
    # … y 3 con solo la grande (enriquecidos antes de la migración 0010)
    for k in keys[MIN_SAMPLES:]:
        db.execute("update dim_album set cover_url = %s, cover_url_md = null, cover_url_sm = null where album_key = %s",
                   (S + "ab67616d0000b273" + "f" * 24, k))
    stats = derive_image_sizes(db)
    assert stats["album · cumplen el patrón"] == MIN_SAMPLES
    assert stats["album · derivadas de Spotify"] == 3
    assert db.execute("select count(*) from dim_album where cover_url_sm like %s",
                      ("%ab67616d00004851" + "f" * 24,)).fetchone()[0] == 3


def test_no_deriva_si_alguna_muestra_no_cumple(db):
    _albums(db, MIN_SAMPLES + 1)
    keys = [r[0] for r in db.execute("select album_key from dim_album order by album_key").fetchall()]
    for i, k in enumerate(keys[:MIN_SAMPLES]):
        h = f"{i:024d}"
        md = S + "ab67616d00001e02" + (h if i else "x" * 24)      # la primera, con otro identificador
        db.execute("update dim_album set cover_url = %s, cover_url_md = %s, cover_url_sm = %s where album_key = %s",
                   (S + "ab67616d0000b273" + h, md, S + "ab67616d00004851" + h, k))
    db.execute("update dim_album set cover_url = %s, cover_url_md = null, cover_url_sm = null where album_key = %s",
               (S + "ab67616d0000b273" + "f" * 24, keys[-1]))
    stats = derive_image_sizes(db)
    assert stats["album · cumplen el patrón"] == MIN_SAMPLES - 1
    assert "album · derivadas de Spotify" not in stats
    assert db.execute("select cover_url_sm from dim_album where album_key = %s", (keys[-1],)).fetchone()[0] is None
