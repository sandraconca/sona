"""Tests de las ventanas mensuales del backfill."""

from datetime import UTC, datetime

from sona_ingest.jobs import monthly_windows


def test_ventanas_mensuales_cubren_el_rango_sin_huecos():
    start = datetime(2023, 11, 1, tzinfo=UTC)
    until = datetime(2024, 2, 10, 15, 30, tzinfo=UTC)

    windows = monthly_windows(start, until)

    assert [w[0].strftime("%Y-%m") for w in windows] == ["2023-11", "2023-12", "2024-01", "2024-02"]
    assert windows[0][0] == start
    assert windows[-1][1] == until                      # el último mes acaba en "until"
    assert all(a[1] == b[0] for a, b in zip(windows, windows[1:]))  # contiguas


def test_reanudar_a_mitad_de_mes():
    windows = monthly_windows(datetime(2024, 1, 20, tzinfo=UTC), datetime(2024, 3, 1, tzinfo=UTC))

    assert windows[0] == (datetime(2024, 1, 20, tzinfo=UTC), datetime(2024, 2, 1, tzinfo=UTC))
    assert len(windows) == 2


def test_rango_vacio():
    t = datetime(2024, 1, 1, tzinfo=UTC)
    assert monthly_windows(t, t) == []
