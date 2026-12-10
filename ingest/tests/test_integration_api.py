"""Integración: la capa de acceso de la web (funciones public.api_*).

En CI no existe el esquema `auth` de Supabase: se crea uno mínimo que imita
lo que usan las funciones (auth.users y auth.uid(), que en Supabase lee el
usuario del JWT de la petición).
"""

import uuid
from datetime import UTC, date, datetime, timedelta

import psycopg
import pytest
from psycopg.types.json import Jsonb

from .test_integration_analytics import URL, db, load  # noqa: F401  (db es una fixture)

pytestmark = pytest.mark.skipif(not URL, reason="sin TEST_DATABASE_URL")

OWNER = uuid.uuid4()
OTHER = uuid.uuid4()


@pytest.fixture
def auth(db):
    db.execute(
        """
        create schema if not exists auth;
        create table if not exists auth.users (id uuid primary key, email text);
        create or replace function auth.uid() returns uuid language sql stable as
            $$ select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid $$;
        """
    )
    db.execute("delete from auth.users")
    db.execute("insert into auth.users (id, email) values (%s, 'Duena@Example.com'), (%s, 'otra@example.com')",
               (OWNER, OTHER))
    db.execute("insert into public.app_config (key, value) values ('owner_email', 'duena@example.com')")
    load(db, [("2026-10-20 10:00", "A", "a", None)])
    return db


def as_user(conn, user):
    conn.execute("select set_config('request.jwt.claim.sub', %s, false)", (str(user) if user else "",))


def test_la_duena_puede_leer(auth):
    as_user(auth, OWNER)                                   # el email se compara sin mayúsculas
    kpis = auth.execute("select public.api_kpis('week', %s)", (date(2026, 10, 20),)).fetchone()[0]
    assert [k["periodo"] for k in kpis] == ["actual", "anterior"]
    top = auth.execute("select public.api_top('artist', 'week', %s, 100)", (date(2026, 10, 20),)).fetchone()[0]
    assert top[0]["name"] == "A" and "image_sm" in top[0]
    assert "analytics_refreshed_at" in auth.execute("select public.api_updated_at()").fetchone()[0]


def test_aviso_de_listenbrainz_solo_si_es_la_fuente(auth):
    as_user(auth, OWNER)
    upd = lambda: auth.execute("select public.api_updated_at()").fetchone()[0]["source_alert"]  # noqa: E731
    assert upd() is None
    auth.execute("insert into ingest_state (key, value) values ('listen_source_health', "
                 "'{\"alert\": true, \"last_listen_at\": \"2026-12-09T09:51:22+00:00\", \"spotify_after\": 4}')")
    assert upd() is None                                   # la fuente aún no es ListenBrainz
    auth.execute("insert into ingest_state (key, value) values ('listen_source', '{\"source\": \"listenbrainz\"}')")
    assert upd() == {"last_listen_at": "2026-12-09T09:51:22+00:00", "spotify_plays": 4}
    auth.execute("update ingest_state set value = value || '{\"alert\": false}' where key = 'listen_source_health'")
    assert upd() is None


def test_todas_las_api_responden(auth):
    """Cada api_* se ejecuta con search_path vacío: una tabla sin esquema en
    alguna función de analytics falla aquí (pasó con api_obsession)."""
    load(auth, [(f"2026-10-2{i % 3} 1{i}:00", "B", "b", "Disco") for i in range(6)])   # una obsesión
    as_user(auth, OWNER)
    d = date(2026, 10, 22)
    calls = [
        ("api_period_bounds('week', %s)", (d,)),
        ("api_kpis('month', %s)", (d,)),
        ("api_series('week', %s)", (d,)),
        ("api_top('track', 'week', %s, 10, 0)", (d,)),
        ("api_top_insights('artist', 'week', %s)", (d,)),
        ("api_clock(%s, %s, 'todos')", (date(2026, 10, 1), d)),
        ("api_franjas(%s, %s, 'finde')", (date(2026, 10, 1), d)),
        ("api_obsession(%s)", (d,)),
        ("api_streaks()", ()),
        ("api_calendar(%s, %s)", (date(2026, 10, 1), d)),
        ("api_updated_at()", ()),
        ("api_obsession_radar(%s)", (d,)),
        ("api_obsession_history('track', 'month', %s)", (d,)),
        ("api_loop_records()", ()),
        ("api_discovery_kpis('month', %s)", (d,)),
        ("api_discoveries('month', %s, 'recent')", (d,)),
        ("api_discovery_rhythm(%s)", (d,)),
        ("api_discovery_cohort(2025)", ()),
        ("api_missed_artists(%s)", (d,)),
        ("api_returned_artists('month', %s)", (d,)),
        ("api_hidden_gems(%s)", (d,)),
        ("api_history_totals()", ()),
        ("api_on_this_day(%s, 'semana')", (d,)),
        ("api_years_overview(%s)", (d,)),
        ("api_eras()", ()),
        ("api_release_years(2026)", ()),
        ("api_milestones()", ()),
        ("api_genre_overview('month', %s)", (d,)),
        ("api_genre_overview('all', %s)", (d,)),
        ("api_microgenres('week', %s)", (d,)),
        ("api_genre_franjas('year', %s)", (d,)),
        ("api_genre_river(%s)", (d,)),
        ("api_period_song('year', %s)", (d,)),
    ]
    for sql, params in calls:
        assert auth.execute(f"select public.{sql}", params).fetchone()[0] is not None, sql
    o = auth.execute("select public.api_obsession(%s)", (d,)).fetchone()[0]
    assert o["name"] == "b" and o["album_name"] == "Disco"
    det = auth.execute("select public.api_obsession_detail('track', %s)", (d,)).fetchone()[0]
    assert det["name"] == "b" and det["album_name"] == "Disco"
    top = auth.execute("select public.api_top('track', 'week', %s, 1, 0)", (d,)).fetchone()[0]
    assert top[0]["name"] == "b" and top[0]["album_name"] == "Disco"


def test_cancion_del_mes_y_del_ano(auth):
    """La canción del periodo es la nº 1 de Tops → Canciones, con su parte del
    total y sus escuchas por mes (Año) o por semana recortada al mes (Mes)."""
    load(auth, [("2025-03-01 10:00", "B", "b", "Disco"), ("2025-03-04 10:00", "B", "b", "Disco"),
                ("2025-03-05 10:00", "B", "b", "Disco"), ("2025-05-02 10:00", "C", "c", "Otro"),
                ("2025-05-03 10:00", "C", "c", "Otro")])
    as_user(auth, OWNER)
    song = lambda p, d: auth.execute("select public.api_period_song(%s, %s)", (p, d)).fetchone()[0]  # noqa: E731
    top = auth.execute("select public.api_top('track', 'year', %s, 1, 0)", (date(2025, 6, 1),)).fetchone()[0][0]
    y = song("year", date(2025, 6, 1))
    assert (y["name"], y["artist_name"], y["album_name"]) == (top["name"], "B", "Disco") == ("b", "B", "Disco")
    assert (y["plays"], y["total_plays"], y["share"], y["days"], y["is_current"]) == (3, 5, 60.0, 3, False)
    assert len(y["buckets"]) == 12 and y["buckets"][2] == {"desde": "2025-03-01", "hasta": "2025-03-31", "escuchas": 3}
    m = song("month", date(2025, 3, 20))
    assert m["share"] == 100.0 and m["days_total"] == 31
    # marzo de 2025 empieza en sábado: la primera «semana» es el 1 y el 2
    assert [(b["desde"], b["hasta"], b["escuchas"]) for b in m["buckets"][:2]] == [
        ("2025-03-01", "2025-03-02", 1), ("2025-03-03", "2025-03-09", 2)]
    assert m["buckets"][-1]["hasta"] == "2025-03-31"
    assert song("month", date(2025, 4, 1)) is None         # mes sin escuchas
    with pytest.raises(psycopg.errors.InvalidParameterValue):
        song("week", date(2025, 3, 20))


@pytest.mark.parametrize("user", [OTHER, None])
def test_otro_usuario_o_sin_sesion_no(auth, user):
    as_user(auth, user)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        auth.execute("select public.api_kpis('week', %s)", (date(2026, 10, 20),))


def test_permisos_de_ejecucion(auth):
    for role in ("anon", "authenticated"):
        auth.execute(f"do $$ begin create role {role} nologin; exception when duplicate_object then null; end $$")
    # Si los roles se crean después de la migración, se aplican los permisos aquí como en Supabase
    auth.execute("revoke execute on function public.api_kpis(text, date) from public")
    auth.execute("grant execute on function public.api_kpis(text, date) to authenticated")
    q = "select has_function_privilege(%s, 'public.api_kpis(text, date)', 'execute')"
    assert auth.execute(q, ("anon",)).fetchone()[0] is False
    assert auth.execute(q, ("authenticated",)).fetchone()[0] is True
    assert auth.execute("select has_function_privilege('anon', 'public._sona_require_owner()', 'execute')").fetchone()[0] is False


def test_guardar_playlist_del_mes_actual_sin_congelar_y_reutilizar_peticion(auth):
    # Solo en el Postgres desechable: sustituye Vault y pg_net, sin red ni claves reales.
    auth.execute("""
        create schema if not exists vault;
        create table if not exists vault.decrypted_secrets (name text primary key, decrypted_secret text);
        insert into vault.decrypted_secrets values ('sona_sync_url', 'https://example.invalid/api/sync'), ('sona_sync_token', 'prueba')
        on conflict (name) do update set decrypted_secret = excluded.decrypted_secret;
        create schema if not exists net;
        create or replace function net.http_post(url text, headers jsonb, body jsonb, timeout_milliseconds int)
        returns bigint language sql as $$ select 1::bigint $$;
    """)
    today = auth.execute("select (now() at time zone 'Europe/Madrid')::date").fetchone()[0]
    month = today.replace(day=1)
    load(auth, [(f"{month} 10:00", "Actual", "Canción actual", None)])
    # Con una sola escucha no entra en la playlist (mínimo de 2, 17/11/2026)
    assert auth.execute("select count(*) from analytics.monthly_selection(%s)", (month,)).fetchone()[0] == 0
    load(auth, [(f"{month} 10:05", "Actual", "Canción actual", None)])
    as_user(auth, OWNER)
    assert auth.execute("select count(*) from monthly_obsession_month where month = %s", (month,)).fetchone()[0] == 0
    job = auth.execute("select public.api_playlist_request(%s, 'create')", (month,)).fetchone()[0]
    again = auth.execute("select public.api_playlist_request(%s, 'create')", (month,)).fetchone()[0]
    assert again == {"job_id": job["job_id"], "reused": True}
    preview = auth.execute("select public.api_monthly_obsession(%s, %s)", (month, today)).fetchone()[0]
    actual = auth.execute("select track_key from analytics.monthly_playlist_selection(%s) order by rank", (month,)).fetchall()
    assert [track["track_key"] for track in preview["tracks"]] == [row[0] for row in actual]


@pytest.mark.parametrize("month", [date(2099, 1, 1), date(2010, 1, 1), None])
def test_no_se_guarda_un_mes_futuro_vacio_o_nulo(auth, month):
    as_user(auth, OWNER)
    with pytest.raises(psycopg.errors.InvalidParameterValue):
        auth.execute("select public.api_playlist_request(%s, 'create')", (month,))


@pytest.mark.parametrize("user", [OTHER, None])
def test_guardar_playlist_sigue_exigiendo_la_propietaria(auth, user):
    as_user(auth, user)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        auth.execute("select public.api_playlist_request('2026-10-01', 'create')")


def test_ahora_suena_desde_spotify(auth):
    # Vault y pg_net simulados: http_post solo anota la llamada
    auth.execute("""
        create schema if not exists vault;
        create table if not exists vault.decrypted_secrets (name text primary key, decrypted_secret text);
        insert into vault.decrypted_secrets values ('sona_sync_url', 'https://example.invalid/api/sync'), ('sona_sync_token', 'prueba')
        on conflict (name) do update set decrypted_secret = excluded.decrypted_secret;
        create schema if not exists net;
        create table if not exists net.calls (url text);
        create or replace function net.http_post(url text, headers jsonb, body jsonb, timeout_milliseconds int)
        returns bigint language sql as $$ insert into net.calls values (url) returning 1::bigint $$;
    """)
    as_user(auth, OWNER)
    np = lambda: auth.execute("select public.api_now_playing()").fetchone()[0]  # noqa: E731
    calls = lambda: auth.execute("select count(*), max(url) from net.calls").fetchone()  # noqa: E731

    # Sin nada de Spotify: el último scrobble, y se pide la canción al servicio una sola vez por minuto
    first = np()
    assert first["nowPlaying"] is False and (first["track"], first["artist"]) == ("a", "A") and first["playedAt"]
    assert np() == first
    assert calls() == (1, "https://example.invalid/api/now-playing")

    def state(value):
        auth.execute("insert into ingest_state (key, value) values ('now_playing', %s) "
                     "on conflict (key) do update set value = excluded.value", (Jsonb(value),))

    song = {"track": "Suena", "artist": "Ella", "album": "Disco", "image": "https://i.scdn.co/image/x"}
    state({"checked_at": datetime.now(UTC).isoformat(), "status": "ok", "current": dict(song, is_playing=True),
           "last": dict(song, is_playing=True, seen_at=datetime.now(UTC).isoformat())})
    assert np() == dict(song, nowPlaying=True, playedAt=None)
    # En pausa (o consulta antigua): «Última escucha» con la hora en que se vio sonar
    seen = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    state({"checked_at": datetime.now(UTC).isoformat(), "status": "ok", "current": dict(song, is_playing=False),
           "last": dict(song, is_playing=True, seen_at=seen)})
    got = np()
    assert got["nowPlaying"] is False and got["track"] == "Suena" and got["playedAt"] == seen
    # Un scrobble más reciente que lo visto en Spotify gana
    state({"checked_at": datetime.now(UTC).isoformat(), "status": "quota", "current": None,
           "last": dict(song, is_playing=True, seen_at="2020-01-01T00:00:00+00:00")})
    assert np()["track"] == "a"

    as_user(auth, OTHER)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        auth.execute("select public.api_now_playing()")
