"""Regla de hinchazón de la vigilancia semanal (función pura, sin base de datos)."""

from sona_ingest.maintenance import MB, BloatReport, assess

def view(total_mb, rows, dead=0):
    return {"heap": int(total_mb * MB * 0.6), "idx": int(total_mb * MB * 0.4), "toast": 0, "rows": rows, "dead": dead}


def test_vista_compacta_no_avisa():
    # Referencia: 150 bytes por fila; 110.000 filas → 15,7 MB esperados
    r = assess({"mv_scrobble": view(16.0, 110_000)}, {"mv_scrobble": 150.0})
    assert r.flagged == [] and not r.significant
    assert r.views["mv_scrobble"]["expected"] == 16_500_000


def test_vista_hinchada_avisa():
    # 31 MB para lo que compacto serían 16,5 → +88 % y 14 MB de exceso
    r = assess({"mv_scrobble": view(31.0, 110_000)}, {"mv_scrobble": 150.0})
    assert r.flagged == ["mv_scrobble"] and r.significant
    assert 14 * MB < r.total_excess < 16 * MB


def test_hinchazon_repartida_cuenta_en_total():
    # Ninguna vista llega al 30 %, pero entre todas suman ≥ 15 MB de exceso
    views = {f"v{i}": view(13.0, 100_000) for i in range(6)}       # esperado 10,0 MB cada una
    r = assess(views, {f"v{i}": 104.86 for i in range(6)})          # ≈ 10 MB / 100.000 filas
    assert r.flagged == [] and r.significant and r.total_excess >= 15 * MB


def test_vista_pequena_o_sin_referencia_no_avisa():
    # +100 % pero solo 1 MB de exceso: por debajo del mínimo de 3 MB
    r = assess({"mv_eras": view(2.0, 10), "mv_nueva": view(50.0, 10)}, {"mv_eras": 104_857.6})
    assert r.flagged == [] and not r.significant
    assert r.views["mv_nueva"]["expected"] is None


def test_solo_avisa_si_la_hinchazon_crece():
    estable = BloatReport(total_excess=int(27.4 * MB), previous_max=int(27.4 * MB))
    assert estable.significant and not estable.growing                # el caso de noviembre: sin correo
    assert not BloatReport(total_excess=int(31 * MB), previous_max=int(27.4 * MB)).growing
    assert BloatReport(total_excess=int(32.5 * MB), previous_max=int(27.4 * MB)).growing
    assert BloatReport(total_excess=int(27 * MB), previous_max=0).growing   # tras compactar vuelve a crecer
    assert BloatReport(total_excess=int(20 * MB)).growing                   # sin historial: regla absoluta
    assert not BloatReport(total_excess=int(10 * MB), previous_max=0).growing   # crece pero poco
