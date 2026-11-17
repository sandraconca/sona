"""Tests de la capa analítica (Fase 3) con datos sintéticos, en un Postgres
desechable (solo en CI, con TEST_DATABASE_URL).

Las horas se escriben en hora de Madrid y se convierten a UTC al cargar,
como hace Last.fm. Las funciones reciben p_now para que el "ahora" sea fijo.
"""

import os
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from sona_ingest.analytics import refresh
from sona_ingest.db import connect, migrate
from sona_ingest.lastfm import Scrobble
from sona_ingest.load import load_scrobbles

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="sin TEST_DATABASE_URL")
MAD = ZoneInfo("Europe/Madrid")


def local(s: str) -> datetime:
    """'2026-10-22 10:00' en hora de Madrid → datetime con zona."""
    return datetime.fromisoformat(s).replace(tzinfo=MAD)


@pytest.fixture
def db():
    with connect(URL) as c:
        c.execute("drop schema if exists analytics cascade; drop schema public cascade; create schema public")
        migrate(c)
        yield c


def load(c, rows, durations=None):
    """rows: (hora local, artista, pista, álbum). durations: {pista: ms}."""
    with c.transaction():
        load_scrobbles(c, [Scrobble(local(ts).astimezone(ZoneInfo("UTC")), artist, None, track, None, album, None, None)
                           for ts, artist, track, album in rows])
    for track, ms in (durations or {}).items():
        c.execute("update dim_track set duration_ms = %s where name = %s", (ms, track))
    refresh(c)


def one(c, sql, *params):
    return c.execute(sql, params).fetchone()


def rows(c, sql, *params):
    return c.execute(sql, params).fetchall()


# ---------------------------------------------------------------------
# Periodos y comparativa justa
# ---------------------------------------------------------------------

def test_semana_en_curso_frente_al_mismo_tramo(db):
    now = local("2026-10-22 10:00")   # jueves
    b = one(db, "select * from analytics.period_bounds('week', %s, %s)", date(2026, 10, 22), now)
    assert b[0] == local("2026-10-19 00:00")          # lunes de esta semana
    assert b[1] == now
    assert b[2] == local("2026-10-12 00:00")          # lunes anterior
    assert b[3] == local("2026-10-15 10:00")          # jueves anterior, misma hora
    assert b[4] is True and b[5] == date(2026, 10, 19) and b[6] == date(2026, 10, 22)


def test_periodo_cerrado_completo(db):
    b = one(db, "select * from analytics.period_bounds('week', %s, %s)", date(2026, 10, 8), local("2026-10-22 10:00"))
    assert (b[0], b[1], b[2], b[3], b[4]) == (local("2026-10-05 00:00"), local("2026-10-12 00:00"),
                                              local("2026-09-28 00:00"), local("2026-10-05 00:00"), False)


@pytest.mark.parametrize("period, now, prev_to", [
    ("month", "2027-03-31 10:00", "2027-02-28 10:00"),     # fin de mes: se recorta
    ("year", "2028-02-29 10:00", "2027-02-28 10:00"),      # 29 de febrero
    ("day", "2026-10-25 12:00", "2026-10-24 12:00"),       # día del cambio de hora (25 h)
])
def test_casos_limite_del_calendario(db, period, now, prev_to):
    n = local(now)
    b = one(db, "select * from analytics.period_bounds(%s, %s, %s)", period, n.date(), n)
    assert b[3] == local(prev_to)


def test_kpis_comparan_el_mismo_tramo_y_usan_hora_local(db):
    load(db, [
        ("2026-10-12 09:00", "A", "a1", None),       # semana anterior, dentro del tramo
        ("2026-10-15 09:00", "A", "a1", None),       # jueves anterior antes de las 10:00 → cuenta
        ("2026-10-15 20:00", "A", "a1", None),       # jueves anterior después de las 10:00 → NO cuenta
        ("2026-10-19 00:30", "B", "b1", None),       # lunes 00:30 local (domingo en UTC) → esta semana
        ("2026-10-19 09:00", "A", "a1", None),
        ("2026-10-22 09:00", "A", "a1", None),
        ("2026-10-22 11:00", "A", "a1", None),       # después de "ahora" → no cuenta
    ])
    k = {r[0]: r for r in rows(db, "select * from analytics.kpis('week', %s, %s)",
                                 date(2026, 10, 22), local("2026-10-22 10:00"))}
    assert k["actual"][3] == 3 and k["anterior"][3] == 2
    assert k["actual"][6] == 2           # artistas únicos (A y B)
    assert k["actual"][9] == 1           # descubrimientos: B
    assert k["actual"][8] == 2           # pistas únicas


def test_dia_en_curso_hasta_la_misma_hora(db):
    load(db, [("2026-10-21 08:00", "A", "a1", None), ("2026-10-21 12:00", "A", "a1", None),
              ("2026-10-22 09:00", "A", "a1", None)])
    k = {r[0]: r[3] for r in rows(db, "select * from analytics.kpis('day', %s, %s)",
                                    date(2026, 10, 22), local("2026-10-22 10:00"))}
    assert k == {"actual": 1, "anterior": 1}


# ---------------------------------------------------------------------
# Minutos
# ---------------------------------------------------------------------

def test_minutos_con_respaldo_y_parte_estimada(db):
    load(db, [("2026-10-20 09:00", "A", "con duración", None),
              ("2026-10-20 10:00", "A", "sin duración", None),          # mediana del artista
              ("2026-10-20 11:00", "B", "otra sin duración", None)],    # mediana global
         durations={"con duración": 240000})
    src = dict(rows(db, "select t.name, m.duration_source from analytics.mv_track_minutes m "
                        "join dim_track t using (track_key)"))
    assert src == {"con duración": "spotify", "sin duración": "artist_median", "otra sin duración": "global_median"}
    k = one(db, "select minutes, minutes_est_pct from analytics.kpis('day', %s, %s) where periodo = 'actual'",
            date(2026, 10, 20), local("2026-10-21 12:00"))
    assert float(k[0]) == 12.0 and float(k[1]) == pytest.approx(66.7, abs=0.1)


# ---------------------------------------------------------------------
# Tops
# ---------------------------------------------------------------------

def week_rows(monday: str, plays: dict, hour=9):
    """plays: {artista: n} → n escuchas repartidas en la semana que empieza en monday."""
    out, d = [], datetime.fromisoformat(monday)
    for artist, n in plays.items():
        for i in range(n):
            out.append((f"{(d + timedelta(days=i % 7)).date()} {hour:02d}:{i:02d}", artist, f"{artist} tema", None))
    return out


def test_top_con_movimiento_y_desempates(db):
    rows_ = (week_rows("2026-10-12", {"X": 5, "Y": 4, "Z": 3})
             + week_rows("2026-10-19", {"Y": 6, "X": 4, "Z": 3, "W": 3}))
    load(db, rows_, durations={"Z tema": 300000, "W tema": 200000})
    top = rows(db, "select rank, name, plays, movement, movement_n, daily, first_played "
                   "from analytics.top('artist', 'week', %s, 10, 0, %s)",
               date(2026, 10, 19), local("2026-10-26 12:00"))
    assert [(r[1], r[3], r[4]) for r in top] == [
        ("Y", "up", 1), ("X", "down", 1),
        ("Z", "same", 0),                  # empate a 3 con W: gana Z por minutos
        ("W", "new", None),
    ]
    assert len(top[0][5]) == 7 and sum(d["escuchas"] for d in top[0][5]) == 6
    assert top[3][6] >= local("2026-10-19 00:00")          # primera escucha de W, esta semana

    ins = one(db, "select * from analytics.top_insights('artist', 'week', %s, %s)",
              date(2026, 10, 19), local("2026-10-26 12:00"))
    assert ins[1] == "Y" and ins[2] == 1 and ins[3] == 1 and float(ins[4]) == 100.0


def test_racha_del_numero_uno(db):
    load(db, week_rows("2026-09-28", {"X": 3}) + week_rows("2026-10-05", {"X": 3, "Y": 1})
         + week_rows("2026-10-12", {"X": 4, "Y": 2}))
    ins = one(db, "select * from analytics.top_insights('artist', 'week', %s, %s)",
              date(2026, 10, 12), local("2026-10-26 12:00"))
    assert ins[1] == "X" and ins[2] == 3


def test_albumes_agrupan_ediciones_y_recopilatorios(db):
    load(db, [("2026-10-20 09:00", "Lorde", "Green Light", "Melodrama"),
              ("2026-10-20 10:00", "Lorde", "Liability", "Melodrama (Deluxe Edition)"),
              ("2026-10-20 11:00", "Varios A", "Canción A", "Verano 2020"),
              ("2026-10-20 12:00", "Varios B", "Canción B", "Verano 2020")])
    db.execute("update dim_album set album_type = 'compilation', spotify_album_id = 'comp1' where name = 'Verano 2020'")
    refresh(db)
    top = rows(db, "select name, subtitle, plays from analytics.top('album', 'day', %s, 10, 0, %s)",
               date(2026, 10, 20), local("2026-10-21 12:00"))
    assert sorted(top) == [("Melodrama", "Lorde", 2), ("Verano 2020", "Varios artistas", 2)]


# ---------------------------------------------------------------------
# Reloj y franjas
# ---------------------------------------------------------------------

def test_reloj_es_media_por_dia(db):
    load(db, [("2026-10-12 09:10", "A", "a1", None), ("2026-10-12 09:40", "A", "a2", None),   # lunes 12
              ("2026-10-17 22:00", "B", "b1", None)])                                         # sábado
    cells = {(r[0], r[1]): r for r in rows(db, "select * from analytics.clock(%s, %s)",
                                             date(2026, 10, 12), date(2026, 10, 25))}
    assert cells[(1, 9)][2] == 2 and cells[(1, 9)][3] == 2 and float(cells[(1, 9)][4]) == 1.0   # 2 lunes en el rango
    finde = rows(db, "select distinct dow from analytics.clock(%s, %s, 'finde')", date(2026, 10, 12), date(2026, 10, 25))
    assert sorted(r[0] for r in finde) == [6, 7]


def test_franjas(db):
    load(db, [("2026-10-12 03:00", "Noct", "n", None), ("2026-10-12 08:00", "A", "a", None),
              ("2026-10-12 09:00", "A", "a2", None), ("2026-10-12 15:00", "B", "b", None),
              ("2026-10-12 22:00", "C", "c", None)])
    f = rows(db, "select franja, plays, pct, artist_name from analytics.franjas(%s, %s)",
             date(2026, 10, 12), date(2026, 10, 12))
    assert [(r[0], r[1], r[3]) for r in f] == [("madrugada", 1, "Noct"), ("mañana", 2, "A"),
                                               ("tarde", 1, "B"), ("noche", 1, "C")]
    assert sum(float(r[2]) for r in f) == pytest.approx(100.0)


# ---------------------------------------------------------------------
# Obsesión
# ---------------------------------------------------------------------

def test_obsesion(db):
    data = []
    # T: 6 escuchas en la ventana (4 seguidas el 20), nada antes → obsesión
    # (el álbum que se muestra es en el que más ha sonado: "Disco", 4 de 6)
    data += [(f"2026-10-20 10:0{i}", "Art", "T", "Disco") for i in range(4)]
    data += [("2026-10-21 10:00", "Art", "T", "Recopilatorio"), ("2026-10-22 10:00", "Art", "T", "Recopilatorio")]
    # U: 10 escuchas en la ventana pero 100 en los 90 días previos → ratio < 2
    data += [(f"2026-10-{17 + i % 5} 12:{i:02d}", "Art", "U", None) for i in range(10)]
    data += [(f"{date(2026, 7, 20) + timedelta(days=i % 85)} 18:{i % 60:02d}", "Art", "U", None) for i in range(100)]
    # V: solo 4 escuchas → no llega al mínimo
    data += [(f"2026-10-19 20:0{i}", "Art", "V", None) for i in range(4)]
    load(db, data)
    o = one(db, "select name, plays_7d, ratio, daily, max_streak, max_streak_date from analytics.obsession(%s)",
            date(2026, 10, 22))
    assert o[0] == "T" and o[1] == 6 and float(o[2]) >= 2
    assert len(o[3]) == 7 and o[3][3] == {"fecha": "2026-10-19", "escuchas": 0}
    assert o[4] == 4 and o[5] == date(2026, 10, 20)
    assert one(db, "select album_name from analytics.obsession(%s)", date(2026, 10, 22))[0] == "Disco"


# ---------------------------------------------------------------------
# Rachas, calendario, series y macrogéneros
# ---------------------------------------------------------------------

def test_rachas(db):
    load(db, [(f"2026-10-0{d} 10:00", "A", "a", None) for d in range(1, 6)]      # 1–5 oct: 5 días
         + [(f"2026-10-{d} 10:00", "A", "a", None) for d in (19, 20, 21)])      # 19–21: 3 días
    s = one(db, "select * from analytics.streaks(%s)", local("2026-10-22 08:00"))   # hoy aún sin escuchas
    assert s[0] == 3 and s[2] == date(2026, 10, 21) and s[3] is False             # sigue viva hasta medianoche
    assert s[4] == 5 and s[5] == date(2026, 10, 1)
    s = one(db, "select * from analytics.streaks(%s)", local("2026-10-23 08:00"))
    assert s[0] == 0                                                              # se rompió ayer


def test_calendario_y_series(db):
    load(db, [("2026-10-19 10:00", "A", "a", None), ("2026-10-19 11:00", "A", "a", None),
              ("2026-10-13 10:00", "A", "a", None)])
    cal = rows(db, "select date, plays from analytics.calendar(%s, %s)", date(2026, 10, 18), date(2026, 10, 20))
    assert cal == [(date(2026, 10, 18), 0), (date(2026, 10, 19), 2), (date(2026, 10, 20), 0)]
    ser = rows(db, "select bucket, cur_plays, prev_plays from analytics.series('week', %s, %s)",
               date(2026, 10, 19), local("2026-10-21 12:00"))
    assert len(ser) == 7
    assert ser[0] == (0, 2, 0) and ser[1] == (1, 0, 1)
    assert ser[6][1] is None                                   # domingo: aún no ha llegado


def test_macro_series(db):
    load(db, [("2026-10-19 10:00", "A", "a", None), ("2026-10-20 10:00", "B", "b", None)])
    db.execute("insert into artist_macro_genre (artist_key, macro, source) "
               "select artist_key, 'Pop', 'manual' from dim_artist where name = 'A'")
    refresh(db)
    s = rows(db, "select bucket_start, macro, plays from analytics.macro_series('week', %s, %s)",
             date(2026, 10, 19), date(2026, 10, 25))
    assert s == [(date(2026, 10, 19), "Pop", 1), (date(2026, 10, 19), "Sin género", 1)]


def test_analytics_no_es_accesible_desde_la_api(db):
    for role in ("anon", "authenticated"):
        db.execute(f"do $$ begin create role {role} nologin; exception when duplicate_object then null; end $$")
    assert one(db, "select has_schema_privilege('anon', 'analytics', 'usage')")[0] is False
    assert one(db, "select has_function_privilege('anon', 'analytics.kpis(text, date, timestamptz)', 'execute')")[0] is False


def test_mantenimiento_registra_tamano_y_avisa(db):
    from sona_ingest.maintenance import run_maintenance

    load(db, [("2026-10-20 10:00", "A", "a", None)])
    size, over, bloat = run_maintenance(db, limit_bytes=1)     # umbral ridículo → debe avisar
    assert over is True and size > 0
    row = one(db, "select db_bytes, jsonb_array_length(largest), dead_tuples ? 'mv_scrobble', "
                  "analytics_views -> 'mv_scrobble' ->> 'rows' from db_size_log")
    assert row[0] == size and row[1] == 10 and row[2] is True and row[3] == "1"
    # La primera vez toma la referencia compacta de cada vista: sin hinchazón
    assert bloat.significant is False and "mv_scrobble" in one(db, "select value -> 'views' from ingest_state "
                                                                   "where key = 'analytics_compact_baseline'")[0]
    assert run_maintenance(db)[1] is False                       # 400 MB: la base de pruebas está muy por debajo


def test_compactacion_manual(db):
    """compact-analytics: estima sin tocar nada y, al aplicar, deja las mismas filas."""
    from sona_ingest.compact import apply, estimate

    load(db, [(f"2026-10-{d:02d} 10:00", "A", f"t{d}", None) for d in range(1, 21)])
    refresh(db)
    refresh(db)                                                  # segundo refresco: CONCURRENTLY
    before = one(db, "select count(*), sum(hashtextextended(t::text, 0)) from analytics.mv_scrobble t")
    est = estimate(db, ["mv_scrobble", "mv_daily_track"])
    assert [e["view"] for e in est] == ["mv_scrobble", "mv_daily_track"] and all(e["compact"] > 0 for e in est)
    assert one(db, "select to_regclass('pg_temp.tmp_mv_scrobble')")[0] is None   # ROLLBACK: no quedan copias
    r = apply(db, ["mv_scrobble"])                               # sin cron en la base de pruebas: no lo toca
    assert r["views"][0]["view"] == "mv_scrobble" and r["db_after"] > 0
    assert one(db, "select count(*), sum(hashtextextended(t::text, 0)) from analytics.mv_scrobble t") == before
    assert one(db, "select pg_try_advisory_lock(7301989)")[0] is True           # bloqueos liberados
    db.execute("select pg_advisory_unlock_all()")


# ---------------------------------------------------------------------
# Cambio de hora (otoño): el día dura 25 horas
# ---------------------------------------------------------------------

def test_cambio_de_hora_octubre(db):
    """25/10/2026: a las 03:00 CEST se vuelve a las 02:00 CET, así que la
    franja 02:00–03:00 ocurre dos veces. Cada escucha se cuenta UNA vez; la
    casilla de las 2 h suma las dos horas reales y el día tiene 25 h."""
    utc = ZoneInfo("UTC")
    times = [
        datetime(2026, 10, 24, 23, 30, tzinfo=utc),   # 01:30 CEST
        datetime(2026, 10, 25, 0, 30, tzinfo=utc),    # 02:30 CEST (primera vez)
        datetime(2026, 10, 25, 1, 30, tzinfo=utc),    # 02:30 CET  (segunda vez)
        datetime(2026, 10, 25, 2, 30, tzinfo=utc),    # 03:30 CET
    ]
    with db.transaction():
        load_scrobbles(db, [Scrobble(t, "Art", None, f"T{i}", None, None, None, None) for i, t in enumerate(times)])
    refresh(db)
    d = date(2026, 10, 25)
    now = local("2026-10-26 12:00")   # el 25 ya ha terminado

    assert rows(db, "select local_hour, plays from analytics.mv_daily_hour where local_date = %s order by 1", d) == \
        [(1, 1), (2, 2), (3, 1)]
    b = one(db, "select cur_from, cur_to from analytics.period_bounds('day', %s, %s)", d, now)
    assert b[1] - b[0] == timedelta(hours=25)
    # Vista por día: 24 casillas (sin la de las 2 repetida), 4 escuchas en total
    series = rows(db, "select bucket, cur_plays from analytics.series('day', %s, %s)", d, now)
    assert len(series) == 24 and series[2] == (2, 2) and sum(p for _, p in series) == 4
    assert one(db, "select plays from analytics.kpis('day', %s, %s) where periodo = 'actual'", d, now)[0] == 4
    # Reloj / mapa de calor: un solo domingo, con 2 escuchas a las 2 h
    assert one(db, "select plays, days from analytics.clock(%s, %s) where dow = 7 and hour = 2", d, d) == (2, 1)
    assert one(db, "select sum(plays) from analytics.clock(%s, %s)", d, d)[0] == 4
    assert one(db, "select plays from analytics.calendar(%s, %s)", d, d)[0] == 4
    assert one(db, "select plays from analytics.franjas(%s, %s) where franja = 'madrugada'", d, d)[0] == 4


# ---------------------------------------------------------------------
# Fase 5 · Obsesión
# ---------------------------------------------------------------------

def test_obsesion_detalle_historial_y_records(db):
    data = []
    # «Flechazo»: canción nueva con 6 escuchas en la semana del 19–25/10 (3 seguidas el 20)
    data += [(f"2026-10-20 10:0{i}", "Art", "T", "Disco") for i in range(3)]
    data += [("2026-10-21 09:00", "Otro", "X", None)]       # corta la racha de seguidas
    data += [(f"2026-10-{d} 11:00", "Art", "T", "Disco") for d in (22, 23, 24)]
    # Otra canción que va subiendo pero no llega a obsesión (3 escuchas, al final de la semana)
    data += [("2026-10-23 18:00", "Otro", "Sube", None), ("2026-10-24 18:00", "Otro", "Sube", None),
             ("2026-10-25 18:00", "Otro", "Sube", None)]
    load(db, data)
    d = date(2026, 10, 25)

    o = one(db, "select analytics.obsession_detail('track', %s)", d)[0]
    assert o["name"] == "T" and o["plays_7d"] == 6 and o["album_name"] == "Disco"
    assert o["extra"]["max_streak"] == 3 and o["day_n"] == 6          # primera escucha el 20
    assert len(o["daily"]) == 30 and o["typical"] is not None        # flechazo reciente: se compara
    assert one(db, "select analytics.obsession_detail('artist', %s)", d)[0] is None   # 6 < 10 escuchas

    radar = rows(db, "select name from analytics.obsession_radar(%s)", d)
    assert [r[0] for r in radar] == ["Sube"]

    h = rows(db, "select period_start, name, status from analytics.obsession_history('track', 'week', %s)", d)
    assert h[0] == (date(2026, 10, 19), "T", "vivo")
    recs = dict((r[0], r[1]) for r in rows(db, "select record, value from analytics.loop_records()"))
    assert recs["seguidas"] == 3 and recs["semanas"] == 1


# ---------------------------------------------------------------------
# Fase 5 · Descubrir
# ---------------------------------------------------------------------

def test_descubrir(db):
    data = [("2017-08-01 10:00", "Viejo", "v", None)]                        # 2017: no cuenta como descubrimiento
    data += [(f"2026-10-{d} 10:00", "Nuevo", "n", None) for d in (20, 21, 22)]   # enganche: 3 días
    data += [("2026-10-22 12:00", "Prueba", "p", None)]
    data += [(f"2024-0{m}-10 10:00", "Antiguo", "a", None) for m in range(1, 10)]
    data += [("2026-10-21 18:00", "Antiguo", "a", None)]                      # ha vuelto tras > 6 meses
    load(db, data)
    db.execute("update dim_artist set lastfm_listeners = 1000 where name = 'Nuevo'")          # 0 en la escala
    db.execute("update dim_artist set lastfm_listeners = 10000000 where name = 'Prueba'")    # 100
    db.execute("refresh materialized view analytics.mv_daily_mainstream")
    d = date(2026, 10, 25)
    now = local("2026-10-25 20:00")

    k = one(db, "select analytics.discovery_kpis('week', %s, %s)", d, now)[0]
    assert k["new_cur"] == 2 and k["share_new_cur"] == 80                    # 4 de 5 escuchas a lo nuevo
    assert k["mainstream_cur"] == 25                                          # (0·3 + 100·1) / 4
    disc = rows(db, "select name, plays, days, total, hooked from analytics.discoveries('week', %s, 'plays', %s)", d, now)
    assert disc == [("Nuevo", 3, 3, 2, 1), ("Prueba", 1, 1, 2, 1)]
    recent_first = rows(db, "select name from analytics.discoveries('week', %s, 'recent', %s)", d, now)
    assert [r[0] for r in recent_first] == ["Prueba", "Nuevo"]
    assert [r[0] for r in rows(db, "select name from analytics.returned_artists('week', %s, %s)", d, now)] == ["Antiguo"]
    coh = one(db, "select analytics.discovery_cohort(2024)")[0]
    assert coh["n"] == 1 and coh["again"] == 1 and coh["next_year"] == 0


def test_viaje_eras_tal_dia_e_hitos(db):
    """Eras con la regla v3 y sus nombres: «Vuelta al <género>» y, si el nombre
    repite el de la era anterior, el artista que más crece entre los que ya
    sonaban en ella (Fred again.. crece más, pero es nuevo)."""
    def plays(day, artist, n):
        return [(f"{day} {10 + i}:00", artist, artist.lower(), None) for i in range(n)]
    data = []
    data += plays("2022-03-01", "Lorde", 3) + plays("2022-09-01", "Lorde", 3)                 # era 1: indie
    data += plays("2023-03-01", "Taylor Swift", 4) + plays("2023-09-01", "Taylor Swift", 4)   # era 2: pop
    data += plays("2023-09-02", "Charli xcx", 1)
    for day in ("2024-03-01", "2024-10-25"):                                                  # nº 1 nuevo y duradero → corte
        data += plays(day, "Charli xcx", 3) + plays(day, "Taylor Swift", 2) + plays(day, "Fred again..", 2)
    data += plays("2025-03-01", "Taylor Swift", 10) + plays("2025-03-02", "Charli xcx", 1)    # suelto: se queda en la era 3
    data += plays("2025-03-03", "Fred again..", 2)
    data += plays("2025-09-01", "Lorde", 5) + plays("2026-03-01", "Lorde", 5)                 # vuelta al indie
    load(db, data)
    db.execute("insert into artist_macro_genre (artist_key, macro, source) "
               "select artist_key, case when name = 'Lorde' then 'Indie y alternativa' else 'Pop' end, 'manual' from dim_artist")
    refresh(db)

    eras = one(db, "select analytics.eras(%s)", date(2026, 10, 25))[0]
    assert [e["name"] for e in eras] == ["Indie con Lorde", "Pop con Taylor Swift", "Pop con Charli xcx", "Vuelta al indie"]
    assert [e["semesters"] for e in eras] == [2, 2, 3, 2]
    assert eras[2]["from"] == "2024-01-01" and eras[2]["to"] == "2025-06-30" and eras[-1]["to"] is None
    assert [a["name"] for a in eras[2]["artists"]] == ["Taylor Swift", "Charli xcx", "Fred again.."]
    assert eras[2]["tracks"][0] == {"track_key": eras[2]["tracks"][0]["track_key"], "name": "taylor swift",
                                    "artist_name": "Taylor Swift", "plays": 14}
    assert eras[2]["albums"] == []                                              # escuchas sin álbum

    hoy = one(db, "select analytics.on_this_day(%s, 'dia')", date(2026, 10, 25))[0]
    assert [h["year"] for h in hoy] == [2025, 2024, 2023, 2022]
    assert hoy[1]["name"] == "charli xcx" and hoy[1]["plays"] == 3 and hoy[0]["track_key"] is None
    mes = one(db, "select analytics.on_this_day(%s, 'mes')", date(2026, 3, 15))[0]
    assert mes[0]["year"] == 2025 and mes[0]["name"] == "taylor swift" and mes[0]["plays"] == 10

    years = one(db, "select analytics.years_overview(%s)", date(2026, 10, 25))[0]
    y2025 = next(y for y in years if y["year"] == 2025)
    assert y2025["top_artist"]["name"] == "Taylor Swift" and y2025["plays"] == 18
    assert y2025["mix"] == {"pop": 13, "indie": 5}

    hitos = one(db, "select analytics.milestones(%s)", local("2026-10-25 20:00"))[0]
    assert hitos["total"] == 52 and [h["mark"] for h in hitos["reached"]] == [1]
    assert hitos["reached"][0]["artist_name"] == "Lorde" and hitos["next"]["mark"] == 1000
    assert one(db, "select analytics.release_years(2025)")[0]["median"] is None   # sin fechas de lanzamiento


def test_generos(db):
    """Reparto, variedad, microgéneros (sin genéricos), franjas del Reloj y río."""
    data = [(f"2026-10-{d:02d} 09:00", "Indie A", "a", None) for d in range(1, 11)]       # mañana
    data += [(f"2026-10-{d:02d} 22:00", "Electro B", "b", None) for d in range(1, 6)]    # noche
    data += [(f"2026-09-{d:02d} 09:00", "Indie A", "a", None) for d in range(1, 3)]
    load(db, data)
    db.execute("insert into artist_macro_genre (artist_key, macro, source) "
               "select artist_key, case when name = 'Indie A' then 'Indie y alternativa' else 'Electrónica y baile' end, 'manual' from dim_artist")
    db.execute("insert into dim_genre (name) values ('indie'), ('dream pop'), ('house')")
    db.execute("insert into genre_macro (genre_key, macro, generic) select genre_key, 'Indie y alternativa', name = 'indie' from dim_genre")
    db.execute("insert into bridge_artist_genre (artist_key, genre_key, source, weight) "
               "select a.artist_key, g.genre_key, 'lastfm', 100 from dim_artist a, dim_genre g "
               "where (a.name = 'Indie A' and g.name in ('indie', 'dream pop')) or (a.name = 'Electro B' and g.name = 'house')")
    refresh(db)
    now = local("2026-10-20 23:00")

    o = one(db, "select analytics.genre_overview('month', %s, %s)", date(2026, 10, 20), now)[0]
    assert o["mix_cur"] == {"Indie y alternativa": 10, "Electrónica y baile": 5}
    assert o["mix_prev"] == {"Indie y alternativa": 2}
    assert 0 < o["variety_cur"] < 100 and o["variety_prev"] == 0
    indie = next(g for g in o["groups"] if g["group"] == "indie")
    assert indie["micro"] == ["dream pop"] and indie["artists"][0]["plays"] == 10       # «indie» es genérico: fuera
    assert indie["riser"] == {"name": "Indie A", "delta": 8}

    tags = rows(db, "select name, plays, prev_rank from analytics.microgenres('month', %s, %s)", date(2026, 10, 20), now)
    assert tags == [("dream pop", 10, 1), ("house", 5, None)]
    fr = rows(db, "select franja, macro, plays from analytics.genre_franjas('month', %s, %s)", date(2026, 10, 20), now)
    assert fr == [(2, "Indie y alternativa", 10), (4, "Electrónica y baile", 5)]
    rio = rows(db, "select quarter, grp, plays from analytics.genre_river(%s)", date(2026, 10, 20))
    assert rio == [(date(2026, 7, 1), "indie", 2), (date(2026, 10, 1), "electronica", 5), (date(2026, 10, 1), "indie", 10)]
    todo = one(db, "select analytics.genre_overview('all', %s, %s)", date(2026, 10, 20), now)[0]
    assert todo["from"] == "2026-09-01" and todo["mix_prev"] == {}


# ---------------------------------------------------------------------
# Fase 6 · Obsesiones mensuales
# ---------------------------------------------------------------------

class _FakeSpotify:
    """Spotify de mentira para crear playlists: puede fallar al añadir canciones."""

    def __init__(self, fail_put=False, existing=None):
        self.fail_put = fail_put
        self.calls = []
        self.existing = existing or []
        self.saved_items = []
        self.created = []           # cuerpos de POST /me/playlists (nombre, descripción, privada)

    def get(self, path, **params):
        self.calls.append(("GET", path))
        if path == "/me/playlists":
            return {"items": self.existing, "next": None}
        return {"id": path.rsplit("/", 1)[1], "is_playable": True}

    def send(self, method, path, body, retry=True):
        self.calls.append((method, path))
        if method == "POST":
            self.created.append(body)
            return {"id": "pl1", "external_urls": {"spotify": "https://open.spotify.com/playlist/pl1"}}
        if self.fail_put:
            raise RuntimeError("Spotify caído")
        self.saved_items.append(body["uris"][:])
        return {"snapshot_id": "s1"}


def _obsession_data(db):
    """Septiembre de 2026: 32 canciones con 2 o más escuchas (las del final empatan
    a 2) y 3 con una sola, que nunca entran (mínimo de 2 escuchas, 17/11/2026)."""
    data = [(f"2026-09-0{1 + i % 9} {10 + i % 10}:00", "A", "uno", None) for i in range(5)]
    data += [(f"2026-09-1{i % 9} 11:00", "B", "dos", None) for i in range(3)]
    data += [(f"2026-09-19 {8 + i % 12:02d}:{i:02d}", f"Art{i}", f"t{i}", None) for i in range(30)]
    data += [(f"2026-09-20 {8 + i % 12:02d}:{i:02d}", f"Art{i}", f"t{i}", None) for i in range(30)]   # 30 con 2 escuchas
    # Una sola escucha y más recientes que todas: a igualdad de reglas ganarían el desempate
    data += [(f"2026-09-29 2{i}:00", "Suelta", f"una vez {i}", None) for i in range(3)]
    load(db, data)
    db.execute("update dim_track set spotify_track_id = 'sp' || track_key")


def test_obsesiones_congelado_orden_y_empate(db):
    _obsession_data(db)
    # Antes de las 72 h no se congela; después, sí (y solo una vez)
    assert one(db, "select analytics.freeze_monthly_obsessions(%s)", local("2026-10-03 23:00"))[0] == 0
    assert one(db, "select analytics.freeze_monthly_obsessions(%s)", local("2026-10-04 00:01"))[0] == 1
    assert one(db, "select analytics.freeze_monthly_obsessions(%s)", local("2026-10-05 10:00"))[0] == 0
    sel = rows(db, "select o.rank, d.name, o.plays from monthly_obsession o join dim_track d using (track_key) "
                   "where month = '2026-09-01' order by rank")
    assert len(sel) == 30 and sel[0][1:] == ("uno", 5) and sel[1][1:] == ("dos", 3)
    # 30 canciones empatadas a 2 escuchas; entran 28 (las de escucha más reciente, a igualdad de minutos)
    assert one(db, "select cut_plays, tied_total, tied_in from monthly_obsession_month") == (2, 30, 28)
    assert sel[2][1] == "t23"                     # la más reciente de las empatadas (20/09 19:23)
    assert not any(name.startswith("una vez") for _, name, _ in sel)


def test_obsesiones_minimo_dos_escuchas(db):
    """Agosto de 2026: solo 2 canciones con 2 o más escuchas → la playlist tiene 2."""
    from sona_ingest.playlists import create_playlist

    data = [(f"2026-08-0{1 + i} 10:00", "A", "tres veces", None) for i in range(3)]
    data += [(f"2026-08-1{i} 11:00", "B", "dos veces", None) for i in range(2)]
    data += [(f"2026-08-2{i} 12:00", f"C{i}", f"una vez {i}", None) for i in range(5)]
    load(db, data)
    db.execute("update dim_track set spotify_track_id = 'sp' || track_key")
    month = date(2026, 8, 1)
    sel = rows(db, "select d.name, s.plays from analytics.monthly_selection(%s) s join dim_track d using (track_key) "
                   "order by s.rank", month)
    assert sel == [("tres veces", 3), ("dos veces", 2)]
    assert one(db, "select count(*) from analytics.monthly_tie(%s)", month)[0] == 0      # sin puesto 30, sin empate
    # Se congela con 2 canciones y la playlist se guarda con esas 2 (no hay que aceptar nada)
    assert one(db, "select analytics.freeze_monthly_obsessions(%s)", local("2026-09-05 10:00"))[0] == 1
    assert one(db, "select tracks, cut_plays from monthly_obsession_month where month = %s", month) == (2, None)
    sp = _FakeSpotify()
    assert create_playlist(db, sp, month, False)["tracks"] == 2
    assert len(sp.saved_items[0]) == 2


def test_playlist_falla_al_anadir_y_se_completa_la_misma(db):
    from sona_ingest.playlists import create_playlist, run_job

    _obsession_data(db)
    db.execute("select analytics.freeze_monthly_obsessions(%s)", (local("2026-10-05 10:00"),))
    month = date(2026, 9, 1)

    # 1.º intento: se crea la playlist, pero falla al añadir las canciones
    sp = _FakeSpotify(fail_put=True)
    job = one(db, "insert into playlist_job (kind, period, action) values ('obsesiones_mensuales', %s, 'create') "
                  "returning id", month)[0]
    assert run_job(db, job, lambda c: sp) == {"status": "failed"}
    assert one(db, "select status, playlist_id from spotify_playlist_created") == ("created", "pl1")
    assert "se usará la misma playlist" in one(db, "select error from playlist_job where id = %s", job)[0]
    # Un aviso repetido de la misma petición no la vuelve a ejecutar
    assert run_job(db, job, lambda c: sp) == {"status": "ignored"}

    # 2.º intento: NO crea otra; sustituye el contenido de la misma
    sp2 = _FakeSpotify()
    r = create_playlist(db, sp2, month, allow_incomplete=False)
    assert r["status"] == "complete" and r["tracks"] == 30
    assert ("POST", "/me/playlists") not in sp2.calls and ("PUT", "/playlists/pl1/items") in sp2.calls
    assert one(db, "select status, tracks_added from spotify_playlist_created") == ("complete", 30)
    # Otro guardado sustituye las canciones de la misma lista, sin duplicarla.
    sp3 = _FakeSpotify()
    assert create_playlist(db, sp3, month, False)["updated"] is True
    assert ("POST", "/me/playlists") not in sp3.calls
    assert sp3.saved_items == sp2.saved_items


def test_playlist_sin_id_no_se_crea_salvo_que_se_acepte(db):
    from sona_ingest.playlists import create_playlist

    _obsession_data(db)
    db.execute("select analytics.freeze_monthly_obsessions(%s)", (local("2026-10-05 10:00"),))
    db.execute("update dim_track set spotify_track_id = null where name = 'dos'")
    month = date(2026, 9, 1)
    sp = _FakeSpotify()
    r = create_playlist(db, sp, month, allow_incomplete=False)
    assert r["status"] == "blocked" and [p["name"] for p in r["problems"]] == ["dos"]
    assert not any(m in ("POST", "PUT") for m, _ in sp.calls)            # nada creado en Spotify
    assert one(db, "select count(*) from spotify_playlist_created")[0] == 0
    # El ID llega más tarde: se usa (no se congeló como ausente)
    db.execute("update dim_track set spotify_track_id = 'tarde' where name = 'dos'")
    assert create_playlist(db, _FakeSpotify(), month, False)["tracks"] == 30


def test_playlist_creada_sin_registrar_se_reutiliza(db):
    from sona_ingest.playlists import create_playlist, playlist_name

    _obsession_data(db)
    db.execute("select analytics.freeze_monthly_obsessions(%s)", (local("2026-10-05 10:00"),))
    month = date(2026, 9, 1)
    # Un intento anterior se quedó en «creating» sin ID (cayó tras crearla en Spotify)
    db.execute("insert into spotify_playlist_created (kind, period, name, description, status, tracks_expected) "
               "values ('obsesiones_mensuales', %s, 'x', 'y', 'creating', 30)", (month,))
    sp = _FakeSpotify(existing=[{"id": "huerfana", "name": playlist_name(month), "external_urls": {}}])
    assert create_playlist(db, sp, month, False)["status"] == "complete"
    assert ("POST", "/me/playlists") not in sp.calls
    assert one(db, "select playlist_id from spotify_playlist_created")[0] == "huerfana"


def test_playlist_sin_congelar_se_guarda_y_actualiza_la_misma(db):
    from sona_ingest.playlists import create_playlist, load_selection

    _obsession_data(db)
    month = date(2026, 9, 1)
    first = _FakeSpotify()
    create_playlist(db, first, month, False)
    assert one(db, "select count(*) from monthly_obsession_month")[0] == 0

    # Entra una canción nueva en el nº 1 y sale la anterior del puesto 30.
    load(db, [(f"2026-09-21 13:{i:02d}", "Nueva artista", "Nueva canción", None) for i in range(10)])
    db.execute("update dim_track set spotify_track_id = 'sp' || track_key where name = 'Nueva canción'")
    songs = load_selection(db, month)
    expected = [f"spotify:track:{s.spotify_id}" for s in songs]
    assert songs[0].name == "Nueva canción"
    assert set(first.saved_items[0]) - set(expected)  # sale una canción
    updated = _FakeSpotify()
    result = create_playlist(db, updated, month, False)
    assert result["updated"] is True and result["url"] == "https://open.spotify.com/playlist/pl1"
    assert ("POST", "/me/playlists") not in updated.calls
    assert updated.saved_items == [expected]         # entradas, salidas y orden nuevos
    assert one(db, "select count(*) from spotify_playlist_created")[0] == 1


def test_playlist_abierta_pasa_a_la_seleccion_congelada_sin_cambiar_id(db):
    from sona_ingest.playlists import create_playlist, load_selection

    _obsession_data(db)
    month = date(2026, 9, 1)
    create_playlist(db, _FakeSpotify(), month, False)
    db.execute("select analytics.freeze_monthly_obsessions(%s)", (local("2026-10-05 10:00"),))
    frozen = [f"spotify:track:{s.spotify_id}" for s in load_selection(db, month)]

    # Tras congelar, una corrección histórica no cambia la selección definitiva.
    load(db, [(f"2026-09-22 13:{i:02d}", "Tardía", "Fuera de la foto", None) for i in range(12)])
    db.execute("update dim_track set spotify_track_id = 'tardia' where name = 'Fuera de la foto'")
    sp = _FakeSpotify()
    create_playlist(db, sp, month, False)
    assert sp.saved_items == [frozen]
    assert ("POST", "/me/playlists") not in sp.calls


def test_actualizacion_fallida_conserva_id_y_fecha_del_ultimo_guardado(db):
    from sona_ingest.playlists import create_playlist, run_job

    _obsession_data(db)
    month = date(2026, 9, 1)
    create_playlist(db, _FakeSpotify(), month, False)
    saved_at = one(db, "select updated_at from spotify_playlist_created")[0]
    job = one(db, "insert into playlist_job (kind, period, action) values ('obsesiones_mensuales', %s, 'create') returning id", month)[0]
    assert run_job(db, job, lambda _: _FakeSpotify(fail_put=True))["status"] == "failed"
    assert one(db, "select playlist_id, status, updated_at from spotify_playlist_created") == ("pl1", "complete", saved_at)
    retry = _FakeSpotify()
    assert create_playlist(db, retry, month, False)["updated"] is True
    assert ("POST", "/me/playlists") not in retry.calls


def test_actualizacion_incompleta_exige_ok_y_conserva_la_playlist(db):
    from sona_ingest.playlists import create_playlist

    _obsession_data(db)
    month = date(2026, 9, 1)
    create_playlist(db, _FakeSpotify(), month, False)
    db.execute("update dim_track set spotify_track_id = null where name = 'dos'")
    blocked = _FakeSpotify()
    assert create_playlist(db, blocked, month, False)["status"] == "blocked"
    assert not any(method in ("POST", "PUT") for method, _ in blocked.calls)
    accepted = _FakeSpotify()
    assert create_playlist(db, accepted, month, True)["tracks"] == 29
    assert ("POST", "/me/playlists") not in accepted.calls
    assert len(accepted.saved_items[0]) == 29
    assert one(db, "select playlist_id, tracks_expected, tracks_added from spotify_playlist_created") == ("pl1", 30, 29)


# ---------------------------------------------------------------------
# Playlists de tus eras (16/11/2026)
# ---------------------------------------------------------------------

def test_nombre_de_las_playlists_de_eras(db):
    assert one(db, "select analytics.era_playlist_name('2017-07-01', '2019-06-30')")[0] == "2017-2019"
    assert one(db, "select analytics.era_playlist_name('2024-01-01', '2024-12-31')")[0] == "2024"
    # La era abierta llega hasta el año en curso
    assert one(db, "select analytics.era_playlist_name('2017-07-01', null)")[0] == f"2017-{datetime.now(MAD).year}"


def test_playlist_de_era_seleccion_guardado_y_actualizacion(db):
    from sona_ingest.playlists import ERAS, create_playlist, load_era_selection, run_job

    def plays(day, artist, n):
        return [(f"{day} {10 + i}:00", artist, artist.lower(), None) for i in range(n)]
    data = plays("2022-03-01", "Lorde", 3) + plays("2022-09-01", "Lorde", 3)
    data += plays("2023-03-01", "Taylor Swift", 4) + plays("2023-09-01", "Taylor Swift", 4)
    for day in ("2024-03-01", "2024-10-25"):
        data += plays(day, "Charli xcx", 3) + plays(day, "Taylor Swift", 2) + plays(day, "Fred again..", 2)
    data += plays("2025-09-01", "Lorde", 5) + plays("2026-03-01", "Lorde", 5)
    load(db, data)
    db.execute("insert into artist_macro_genre (artist_key, macro, source) "
               "select artist_key, case when name = 'Lorde' then 'Indie y alternativa' else 'Pop' end, 'manual' from dim_artist")
    db.execute("update dim_track set spotify_track_id = 'sp' || track_key")
    refresh(db)

    eras = rows(db, "select era_from, era_to, is_open, analytics.era_playlist_name(era_from, era_to) "
                    "from analytics.era_list() order by era_from")
    assert len(eras) >= 2 and eras[-1][2] is True and not any(e[2] for e in eras[:-1])
    for era_from, era_to, _, name in eras[:-1]:
        assert name == (str(era_from.year) if era_from.year == era_to.year else f"{era_from.year}-{era_to.year}")

    # Selección: solo escuchas dentro de la era, ordenadas por escuchas
    era_from, era_to = eras[-2][0], eras[-2][1]
    songs = load_era_selection(db, era_from)
    expected = rows(db, "select track_key, sum(plays) from analytics.mv_daily_track where local_date between %s and %s "
                        "group by track_key order by 2 desc", era_from, era_to)
    assert [s.rank for s in songs] == list(range(1, len(expected) + 1))
    assert {s.track_key for s in songs} == {k for k, _ in expected} and songs[0].track_key == expected[0][0]

    # Guardar: crea una privada con el nombre de los años; volver a guardar actualiza la misma
    first = _FakeSpotify()
    result = create_playlist(db, first, era_from, False, ERAS)
    assert result["status"] == "complete" and result["updated"] is False
    assert first.created[0]["name"] == eras[-2][3] and first.created[0]["public"] is False
    assert first.saved_items == [[f"spotify:track:{s.spotify_id}" for s in songs]]
    again = _FakeSpotify()
    assert create_playlist(db, again, era_from, False, ERAS)["updated"] is True
    assert ("POST", "/me/playlists") not in again.calls
    assert rows(db, "select kind, period, name, status from spotify_playlist_created") ==         [("eras", era_from, eras[-2][3], "complete")]

    # La petición de la web lleva el tipo: comprobar la era abierta usa sus canciones
    open_from = eras[-1][0]
    job = one(db, "insert into playlist_job (kind, period, action) values ('eras', %s, 'check') returning id", open_from)[0]
    assert run_job(db, job, lambda _: _FakeSpotify())["status"] == "done"
    checked = one(db, "select result ->> 'checked' from playlist_job where id = %s", job)[0]
    assert int(checked) == len(load_era_selection(db, open_from)) > 0
