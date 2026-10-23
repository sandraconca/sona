"""Reparto de "completar por ID" entre pistas y artistas (enrich.track_share)."""
import pytest

from sona_ingest.enrich import ARTIST_RECENT_SHARE, track_share


def test_proporcional_sin_artistas_recientes():
    assert track_share(900, 100, 0) == pytest.approx(0.9)


def test_minimo_para_artistas_recientes():
    # ~17.800 pistas frente a ~300 artistas: sin la reserva, los artistas tendrían ~2 %
    assert track_share(17_800, 300, 40) == pytest.approx(1 - ARTIST_RECENT_SHARE)


def test_la_reserva_no_quita_si_los_artistas_ya_tienen_mas():
    assert track_share(100, 900, 50) == pytest.approx(0.1)


def test_sin_pistas_todo_para_artistas():
    assert track_share(0, 300, 40) == 0.0
    assert track_share(0, 0, 0) == 0.0
