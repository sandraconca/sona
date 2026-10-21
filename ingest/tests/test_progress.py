"""Tests de las líneas de progreso y del cortacircuitos."""

import logging

import pytest

from sona_ingest.enrich import MAX_CONSECUTIVE_ERRORS, PROGRESS_EVERY, Progress, TooManyErrors


def test_una_linea_cada_50(caplog):
    caplog.set_level(logging.INFO)
    p = Progress("Prueba", pending=200)
    for _ in range(PROGRESS_EVERY * 2 + 3):
        p.record("done")
    p.finish()
    lines = [r.getMessage() for r in caplog.records if "Prueba" in r.getMessage()]
    assert len(lines) == 3  # a los 50, a los 100 y la final (103)
    assert "103 procesados · 103 hechos" in lines[-1] and "faltan ~" in lines[-1]


def test_cortacircuitos_por_errores_seguidos():
    p = Progress("Prueba", pending=100)
    for _ in range(MAX_CONSECUTIVE_ERRORS - 1):
        p.record("error")
    p.record("done")  # un acierto reinicia la cuenta
    for _ in range(MAX_CONSECUTIVE_ERRORS - 1):
        p.record("error")
    with pytest.raises(TooManyErrors):
        p.record("error")
