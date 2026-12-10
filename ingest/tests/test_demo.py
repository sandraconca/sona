"""Demo pública: las claves y el rango coinciden con la web (web/src/lib/demo.test.ts)."""

from datetime import date

from sona_ingest import demo


def test_claves_iguales_que_la_web():
    assert demo.key({"p_entity": "track", "p_period": "year", "p_anchor": "2025-01-01"}) == \
        '{"p_anchor":"2025-01-01","p_entity":"track","p_period":"year"}'
    assert demo.key({"p_year": 2024}) == '{"p_year":2024}'


def test_anclas_y_llamadas():
    assert demo.anchors("week")[0] == date(2022, 12, 26)          # la semana del 1/1/2023
    assert demo.anchors("year") == [date(2023, 1, 1), date(2024, 1, 1), date(2025, 1, 1)]
    files = {f for f, _, _ in demo.calls()}
    # Mismo reparto en ficheros que demoFile() de la web
    assert {"api_top.day.2024", "api_kpis.year", "api_period_song", "api_genre_overview.all"} <= files
    assert ("api_top.year", "api_top", {"p_entity": "track", "p_period": "year", "p_anchor": "2025-01-01"}) in demo.calls()
