"""Seguridad del endpoint y recuperación de una publicación interrumpida."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest

from sona_ingest import sync, sync_http


@pytest.fixture
def scenario(monkeypatch):
    loaded = datetime(2026, 10, 26, 10, tzinfo=UTC)
    states = {
        "backfill": {"completed_at": loaded.isoformat()},
        "analytics_refreshed_at": {"at": loaded.isoformat(), "source_loaded_at": loaded.isoformat()},
    }
    conn = Mock()
    conn.execute.return_value.fetchone.return_value = (loaded,)

    @contextmanager
    def lock(_):
        yield True

    monkeypatch.setattr(sync, "ingest_lock", lock)
    monkeypatch.setattr(sync, "get_state", lambda _, key: states.get(key))
    monkeypatch.setattr(sync, "set_state", lambda _, key, value: states.update({key: value}))
    incremental = Mock(return_value=0)
    refresh = Mock()
    monkeypatch.setattr(sync, "run_incremental", incremental)
    monkeypatch.setattr(sync, "refresh", refresh)
    return conn, states, incremental, refresh, loaded


def test_sin_escuchas_nuevas_confirma_actividad_sin_recalcular(scenario):
    conn, states, _, refresh, _ = scenario
    assert sync.run_sync(conn, Mock())["refreshed"] is False
    refresh.assert_not_called()
    assert states["sync_succeeded_at"]["at"]


def test_con_spotify_como_fuente_no_toca_lastfm(monkeypatch, scenario):
    conn, states, incremental, refresh, _ = scenario
    states["listen_source"] = {"source": "spotify", "since": "2026-12-01T10:54:07+00:00"}
    spotify = Mock(return_value=3)
    monkeypatch.setattr(sync, "run_spotify_incremental", spotify)
    lastfm = Mock(side_effect=AssertionError("no debe crear el cliente de Last.fm"))
    assert sync.run_sync(conn, lastfm)["inserted"] == 3
    spotify.assert_called_once()
    incremental.assert_not_called()
    refresh.assert_called_once_with(conn)


def test_si_spotify_falla_no_se_declara_exito(monkeypatch, scenario):
    conn, states, _, _, _ = scenario
    states["listen_source"] = {"source": "spotify", "since": "2026-12-01T10:54:07+00:00"}
    monkeypatch.setattr(sync, "run_spotify_incremental", Mock(side_effect=RuntimeError("caído")))
    with pytest.raises(RuntimeError):
        sync.run_sync(conn, Mock())
    assert "sync_succeeded_at" not in states


def test_refresca_antes_de_marcar_la_sincronizacion_completa(scenario):
    conn, states, incremental, refresh, _ = scenario
    incremental.return_value = 12
    refresh.side_effect = lambda _: pytest.fail("éxito prematuro") if "sync_succeeded_at" in states else None
    assert sync.run_sync(conn, Mock())["inserted"] == 12
    refresh.assert_called_once_with(conn)
    assert "sync_succeeded_at" in states


def test_reintenta_refresco_fallido_aunque_el_lote_ya_este_guardado(scenario):
    conn, states, _, refresh, loaded = scenario
    states["analytics_refreshed_at"]["source_loaded_at"] = (loaded - timedelta(hours=1)).isoformat()
    refresh.side_effect = RuntimeError("refresco interrumpido")
    with pytest.raises(RuntimeError):
        sync.run_sync(conn, Mock())
    assert "sync_succeeded_at" not in states
    refresh.side_effect = None
    assert sync.run_sync(conn, Mock())["refreshed"] is True
    assert refresh.call_count == 2


def test_sin_backfill_no_inventa_una_sincronizacion_correcta(scenario):
    conn, states, incremental, _, _ = scenario
    states.pop("backfill")
    with pytest.raises(RuntimeError, match="backfill"):
        sync.run_sync(conn, Mock())
    incremental.assert_not_called()
    assert "sync_succeeded_at" not in states


def test_ingesta_ocupada_no_escribe_ni_declara_exito(monkeypatch, scenario):
    conn, states, incremental, _, _ = scenario

    @contextmanager
    def busy(_):
        yield False

    monkeypatch.setattr(sync, "ingest_lock", busy)
    assert sync.run_sync(conn, Mock()) == {"status": "busy"}
    incremental.assert_not_called()
    assert "sync_succeeded_at" not in states


@pytest.mark.parametrize("header", [None, "", "Bearer incorrecto", "Basic secreto", "Bearer 🍎"])
def test_endpoint_rechaza_peticion_sin_secreto_antes_de_abrir_la_base(monkeypatch, header):
    monkeypatch.setenv("CRON_SECRET", "secreto")
    connect = Mock()
    monkeypatch.setattr(sync_http, "connect", connect)
    assert sync_http.handle_sync(header)[0] == 401
    connect.assert_not_called()


def test_endpoint_falla_cerrado_sin_configuracion(monkeypatch):
    monkeypatch.delenv("CRON_SECRET", raising=False)
    assert sync_http.handle_sync("Bearer ")[0] == 503


def test_error_de_conexion_no_expone_credenciales(monkeypatch, caplog):
    monkeypatch.setenv("CRON_SECRET", "secreto")
    monkeypatch.setattr(sync_http, "require", lambda *_: {"LASTFM_API_KEY": "privada", "LASTFM_USER": "u"})
    monkeypatch.setattr(sync_http, "db_url", Mock(side_effect=RuntimeError("postgres://clave-privada")))
    code, body = sync_http.handle_sync("Bearer secreto")
    assert code == 503
    assert "clave-privada" not in str(body) + caplog.text


def test_con_listenbrainz_spotify_hace_de_reserva_aunque_falle(monkeypatch, scenario):
    from sona_ingest import listenbrainz
    conn, states, incremental, _, _ = scenario
    states["listen_source"] = {"source": "listenbrainz", "since": "2026-12-01T10:54:07+00:00", "user": "u"}
    backup = Mock()
    monkeypatch.setattr(listenbrainz, "listenbrainz_client", Mock())
    monkeypatch.setattr(listenbrainz, "check_backup", backup)
    monkeypatch.setattr(listenbrainz, "run_listenbrainz_incremental", Mock(return_value=4))
    lastfm = Mock(side_effect=AssertionError("no debe crear el cliente de Last.fm"))
    assert sync.run_sync(conn, lastfm)["inserted"] == 4
    incremental.assert_not_called()
    backup.assert_called_once()

    monkeypatch.setattr(listenbrainz, "run_listenbrainz_incremental", Mock(side_effect=RuntimeError("caído")))
    states.pop("sync_succeeded_at")
    with pytest.raises(RuntimeError):
        sync.run_sync(conn, lastfm)
    assert backup.call_count == 2 and "sync_succeeded_at" not in states
