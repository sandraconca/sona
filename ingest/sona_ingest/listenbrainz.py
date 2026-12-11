"""Escuchas desde ListenBrainz (decisión del 09/12/2026).

Desde el 01/12/2026 Last.fm exige Pro al dueño de la clave de API para leer
(error 33). ListenBrainz importa los scrobbles de la cuenta de Last.fm con SU
clave y los publica en su API, que es pública (sin claves). Comprobado el
09/12/2026: mismas horas al segundo y mismos nombres que la API de Last.fm, así
que sus escuchas encajan con todo el histórico y la carga idempotente
(mismo segundo + misma pista) evita duplicados al repasar un tramo.

Cada sincronización:

1. Lee de ListenBrainz lo posterior al último scrobble guardado menos 48 h (los
   scrobbles del móvil sin conexión llegan tarde) y lo carga en ``fact_scrobble``.
   Solo se aceptan las escuchas que vienen del importador de Last.fm: si algún
   día se conecta Spotify directamente a ListenBrainz, sus escuchas (con otras
   horas) duplicarían las mismas canciones.
2. Spotify como reserva (``check_backup``): captura las últimas 50 escuchas y las
   empareja con los scrobbles, pero NO añade nada.
3. Aviso (``health``): si Spotify ha registrado al menos 3 escuchas posteriores a
   la última de ListenBrainz y la más antigua acabó hace más de 24 h,
   ListenBrainz se ha retrasado o ha dejado de importar. La web lo muestra.

El cambio de fuente (``switch``) sustituye las escuchas posteriores al corte por
las de ListenBrainz en una sola transacción.
"""

from __future__ import annotations

import json
import logging
import random
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg
import requests

from . import recent
from .db import finish_run, get_state, set_state, start_run
from .lastfm import Scrobble
from .load import load_scrobbles
from .sources import LISTENBRAINZ, SOURCE_KEY, current_source, source_since, source_state

log = logging.getLogger(__name__)

API_ROOT = "https://api.listenbrainz.org/1"
USER_AGENT = "sona-ingest/1.0 (uso personal)"
PAGE = 1000                    # máximo que admite la API por petición
MAX_PAGES = 50                 # tope de seguridad (50.000 escuchas)
LOOKBACK = timedelta(hours=48)  # como el incremental de Last.fm
LASTFM_IMPORTER = "ListenBrainz lastfm importer"   # submission_client de las importadas

STATE_KEY = "listenbrainz"            # última lectura y última escucha vista
HEALTH_KEY = "listen_source_health"   # el aviso que lee la web
# ListenBrainz importa de Last.fm por tandas, no al momento: medido el 11/12/2026,
# entre tandas pasan de 2,5 a 13 h y cada escucha tarda de 2 a 6 h en llegar
# (hasta 15 h de noche). Con 3 h el aviso saltaba sin haber ningún fallo.
ALERT_AFTER = timedelta(hours=24)
ALERT_MIN_PLAYS = 3            # una sola escucha corta de Spotify no la cuenta Last.fm
BACKUP_MATCH_LOOKBACK = timedelta(days=30)   # al cambiar de fuente: reemparejar todo diciembre


class ListenBrainzError(Exception):
    pass


# ---------------------------------------------------------------------
# Parseo (funciones puras)
# ---------------------------------------------------------------------

def _text(value: Any) -> str | None:
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def is_from_lastfm(item: dict[str, Any]) -> bool:
    info = (item.get("track_metadata") or {}).get("additional_info") or {}
    return str(info.get("submission_client") or "").startswith(LASTFM_IMPORTER)


def parse_listen(item: dict[str, Any]) -> Scrobble | None:
    """Una escucha de ``/user/{u}/listens`` en el mismo formato que daba Last.fm.

    Los MBID son los que traía Last.fm (``lastfm_*_mbid``), no los que calcula
    ListenBrainz (``mbid_mapping``), para que coincidan con el histórico.
    ListenBrainz no trae la portada de Last.fm: la pone el enriquecimiento.
    """
    md = item.get("track_metadata") or {}
    info = md.get("additional_info") or {}
    artist, track, ts = _text(md.get("artist_name")), _text(md.get("track_name")), item.get("listened_at")
    if not artist or not track or not isinstance(ts, int):
        return None
    return Scrobble(
        played_at_utc=datetime.fromtimestamp(ts, tz=UTC),
        artist_name=artist,
        artist_mbid=_text(info.get("lastfm_artist_mbid")),
        track_name=track,
        track_mbid=_text(info.get("lastfm_track_mbid")),
        album_name=_text(md.get("release_name")),
        album_mbid=_text(info.get("lastfm_release_mbid")),
        image_url=None,
    )


# ---------------------------------------------------------------------
# Cliente
# ---------------------------------------------------------------------

class ListenBrainzClient:
    """Lectura de la API pública. Respeta el límite de peticiones (cabeceras
    X-RateLimit-*) y reintenta con espera los errores pasajeros."""

    def __init__(self, user: str, session: requests.Session | None = None, timeout: float = 30,
                 max_retries: int = 4, sleep: Callable[[float], None] = time.sleep):
        self.user = user
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})
        self.timeout, self.max_retries, self.sleep = timeout, max_retries, sleep

    def _get(self, path: str, **params: Any) -> dict[str, Any]:
        url = f"{API_ROOT}{path}"
        for attempt in range(self.max_retries + 1):
            try:
                r = self.session.get(url, params=params, timeout=self.timeout)
            except requests.RequestException as exc:
                if attempt == self.max_retries:
                    raise ListenBrainzError(f"sin respuesta de ListenBrainz ({type(exc).__name__})") from exc
                self.sleep(2 ** attempt + random.random())
                continue
            if r.status_code == 200:
                return r.json()
            if r.status_code == 429 or r.status_code >= 500:
                if attempt == self.max_retries:
                    break
                wait = r.headers.get("X-RateLimit-Reset-In") if r.status_code == 429 else None
                self.sleep(min(float(wait) + 1, 60) if wait else 2 ** attempt + random.random())
                continue
            raise ListenBrainzError(f"ListenBrainz respondió {r.status_code}")
        raise ListenBrainzError(f"ListenBrainz respondió {r.status_code} tras {self.max_retries} reintentos")

    def iter_listens(self, after: datetime) -> Iterator[dict[str, Any]]:
        """Escuchas con hora > ``after``, de la más reciente a la más antigua.

        Se pagina hacia atrás con ``max_ts`` (exclusivo). Para no perder escuchas
        que comparten segundo con el borde de una página, la siguiente empieza un
        segundo después y se descartan las repetidas.
        """
        limit = int(after.timestamp())
        max_ts: int | None = None
        seen: set[tuple[int, str]] = set()
        for _ in range(MAX_PAGES):
            params: dict[str, Any] = {"count": PAGE}
            if max_ts is not None:
                params["max_ts"] = max_ts
            listens = self._get(f"/user/{self.user}/listens", **params)["payload"]["listens"]
            for item in listens:
                key = (item.get("listened_at"), item.get("recording_msid") or "")
                if item.get("listened_at", 0) > limit and key not in seen:
                    seen.add(key)
                    yield item
            if len(listens) < PAGE:
                return
            oldest = min(item["listened_at"] for item in listens)
            if oldest <= limit or (max_ts is not None and oldest + 1 >= max_ts):
                return
            max_ts = oldest + 1
        raise ListenBrainzError(f"más de {MAX_PAGES} páginas: rango demasiado grande")


def fetch_scrobbles(client: ListenBrainzClient, after: datetime) -> tuple[list[Scrobble], int]:
    """Escuchas importadas de Last.fm posteriores a ``after`` (y cuántas se ignoran)."""
    scrobbles, ignored = [], 0
    for item in client.iter_listens(after):
        s = parse_listen(item) if is_from_lastfm(item) else None
        if s is None:
            ignored += 1
        else:
            scrobbles.append(s)
    scrobbles.sort(key=lambda s: s.played_at_utc)
    return scrobbles, ignored


def listenbrainz_client(conn: psycopg.Connection) -> ListenBrainzClient:
    user = source_state(conn).get("user")
    if not user:
        raise RuntimeError("Falta el usuario de ListenBrainz (use-listenbrainz --user …).")
    return ListenBrainzClient(user)


# ---------------------------------------------------------------------
# Sincronización
# ---------------------------------------------------------------------

def run_listenbrainz_incremental(conn: psycopg.Connection, client: ListenBrainzClient) -> int:
    """Carga las escuchas nuevas de ListenBrainz. Devuelve cuántas se han añadido."""
    if current_source(conn) != LISTENBRAINZ:
        raise RuntimeError("La fuente activa no es ListenBrainz.")
    since = source_since(conn)
    last = conn.execute("select max(played_at_utc) from fact_scrobble").fetchone()[0]
    start = max(since, last - LOOKBACK) if last else since
    end = datetime.now(UTC).replace(microsecond=0)
    run_id = start_run(conn, "incremental", start, end)
    read = 0
    try:
        scrobbles, ignored = fetch_scrobbles(client, start)
        read = len(scrobbles)
        with conn.transaction():
            new = load_scrobbles(conn, scrobbles)
            # La última escucha vista nunca retrocede (una lectura vacía no la borra)
            prev = (get_state(conn, STATE_KEY) or {}).get("latest_listen_at")
            seen = [s.played_at_utc for s in scrobbles] + ([datetime.fromisoformat(prev)] if prev else [])
            set_state(conn, STATE_KEY, {"last_run_at": end.isoformat(), "ignored": ignored,
                                        "latest_listen_at": max(seen).isoformat() if seen else None})
        finish_run(conn, run_id, "ok", read, new)
    except Exception as exc:
        detail = str(exc)[:300] if isinstance(exc, (RuntimeError, ListenBrainzError)) else ""
        finish_run(conn, run_id, "error", read, 0, f"ListenBrainz: {type(exc).__name__} {detail}".strip())
        raise
    log.info("ListenBrainz desde %s: %d leídas, %d nuevas (%d ignoradas).",
             start.strftime("%Y-%m-%d %H:%M"), read, new, ignored)
    return new


# ---------------------------------------------------------------------
# Spotify de reserva y aviso
# ---------------------------------------------------------------------

def _mode(conn: psycopg.Connection) -> str:
    return (get_state(conn, recent.CALIBRATION_KEY) or {}).get("mode", "end")


def health(conn: psycopg.Connection, spotify_status: str | None = None, now: datetime | None = None) -> dict:
    """¿Se ha quedado atrás ListenBrainz? Compara su última escucha con lo que ha
    capturado Spotify después. Guarda el resultado (lo lee la web) y lo devuelve."""
    now = now or datetime.now(UTC)
    latest = conn.execute("select max(played_at_utc) from fact_scrobble").fetchone()[0]
    plays = conn.execute(
        "select played_at_utc, duration_ms from spotify_recent_play "
        "where scrobble_id is null and played_at_utc > %s", (latest,),
    ).fetchall() if latest else []
    mode = _mode(conn)
    # Escuchas de Spotify que EMPEZARON después de la última de ListenBrainz (1 min de margen)
    ends = [p for p, d in plays if recent.estimated_start(p, d, mode) > latest + timedelta(minutes=1)]
    alert = len(ends) >= ALERT_MIN_PLAYS and now - min(ends) >= ALERT_AFTER
    state = {"checked_at": now.isoformat(), "alert": alert,
             "last_listen_at": latest.isoformat() if latest else None,
             "spotify_after": len(ends), "spotify": spotify_status}
    set_state(conn, HEALTH_KEY, state)
    if alert:
        log.warning("ListenBrainz no trae escuchas desde %s; Spotify ha registrado %d desde entonces.",
                    latest.isoformat(), len(ends))
    return state


def check_backup(conn: psycopg.Connection, client_factory: Callable[[psycopg.Connection], Any]) -> dict:
    """Spotify de reserva: captura (1 GET) y empareja, sin añadir escuchas.
    Nunca tumba la sincronización: un fallo de Spotify solo queda anotado."""
    from .enrich import SPOTIFY_PAUSE_KEY, GetBudget, spotify_blocked_until
    from .spotify import SpotifyBlocked

    status = "ok"
    try:
        if get_state(conn, SPOTIFY_PAUSE_KEY):
            status = "en pausa"
        elif until := spotify_blocked_until(conn):
            status = f"esperando hasta {until.isoformat()}"
        else:
            gets = GetBudget(conn)
            client = client_factory(conn)
            try:
                recent.capture(conn, client, lambda: gets.consume(reserved=True))
            except SpotifyBlocked as exc:
                gets.exhaust_until(exc.until)   # cuota agotada: no insistir antes de tiempo
                raise
    except Exception as exc:   # noqa: BLE001  (solo el tipo: los mensajes de red pueden llevar URLs)
        status = f"error: {type(exc).__name__}"
        log.warning("Spotify (reserva) · %s", status)
    try:
        recent.match(conn, _mode(conn))
    except psycopg.Error as exc:
        log.warning("Spotify (reserva) · no se pudo emparejar (%s).", type(exc).__name__)
    return health(conn, status)


# ---------------------------------------------------------------------
# Cambio de fuente
# ---------------------------------------------------------------------

def _counts(conn: psycopg.Connection) -> dict[str, int]:
    return dict(zip(("artistas", "albumes", "pistas"), conn.execute(
        "select (select count(*) from dim_artist), (select count(*) from dim_album), (select count(*) from dim_track)"
    ).fetchone()))


def export_after(conn: psycopg.Connection, since: datetime, path: Path) -> int:
    """Copia en JSON de las escuchas posteriores al corte (y su enlace con Spotify)."""
    rows = conn.execute(
        """
        select f.scrobble_id, f.played_at_utc, f.track_key, f.artist_key, f.album_key, f.loaded_at,
               a.name, t.name, al.name, r.played_at_utc
          from fact_scrobble f join dim_track t using (track_key) join dim_artist a on a.artist_key = f.artist_key
          left join dim_album al on al.album_key = f.album_key
          left join spotify_recent_play r on r.scrobble_id = f.scrobble_id
         where f.played_at_utc > %s order by f.played_at_utc
        """, (since,)).fetchall()
    cols = ("scrobble_id", "played_at_utc", "track_key", "artist_key", "album_key", "loaded_at",
            "artista", "pista", "album", "spotify_played_at")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"since": since.isoformat(), "listen_source": get_state(conn, SOURCE_KEY),
                                "escuchas": [dict(zip(cols, r)) for r in rows]},
                               ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return len(rows)


def switch(conn: psycopg.Connection, client: ListenBrainzClient, apply: bool,
           export_to: Path | None = None) -> dict[str, Any]:
    """Sustituye las escuchas posteriores al corte por las de ListenBrainz.

    Sin ``apply`` lo hace todo dentro de una transacción que se deshace al final:
    da los números exactos sin cambiar nada. Con ``apply``, antes exporta lo que
    va a borrar (``export_to``) y luego todo va en una sola transacción.
    """
    since = source_since(conn) or conn.execute("select max(played_at_utc) from fact_scrobble").fetchone()[0]
    if since is None:
        raise RuntimeError("No hay escuchas: primero hace falta el backfill.")
    scrobbles, ignored = fetch_scrobbles(client, since)
    if not scrobbles:
        raise RuntimeError("ListenBrainz no devuelve escuchas posteriores al corte: no se cambia nada.")
    if apply and export_to is None:
        raise RuntimeError("Falta el fichero de copia de las escuchas que se van a sustituir.")

    stats: dict[str, Any] = {"since": since, "listenbrainz": len(scrobbles), "ignoradas": ignored,
                             "primera": scrobbles[0].played_at_utc, "ultima": scrobbles[-1].played_at_utc}
    if apply:
        stats["copia"] = export_after(conn, since, export_to)
    before = _counts(conn)
    with conn.transaction(force_rollback=not apply):
        stats["borradas"] = conn.execute(
            "select count(*) from fact_scrobble where played_at_utc > %s", (since,)).fetchone()[0]
        # Los enlaces de Spotify se quitan (se vuelven a emparejar después); la captura se conserva
        conn.execute("update spotify_recent_play set scrobble_id = null, diff_s = null where scrobble_id in "
                     "(select scrobble_id from fact_scrobble where played_at_utc > %s)", (since,))
        conn.execute("delete from fact_scrobble where played_at_utc > %s", (since,))
        stats["cargadas"] = load_scrobbles(conn, scrobbles)
        after = _counts(conn)
        stats["nuevas"] = {k: after[k] - before[k] for k in after}
        stats["pistas_sin_escuchas"] = conn.execute(
            "select coalesce(json_agg(a.name || ' - ' || t.name), '[]') from dim_track t "
            "join dim_artist a using (artist_key) "
            "where not exists (select 1 from fact_scrobble f where f.track_key = t.track_key)").fetchone()[0]
        set_state(conn, SOURCE_KEY, {"source": LISTENBRAINZ, "since": since.astimezone(UTC).isoformat(),
                                     "user": client.user, "changed_at": datetime.now(UTC).isoformat(),
                                     "previous": source_state(conn)})
        set_state(conn, STATE_KEY, {"last_run_at": datetime.now(UTC).isoformat(), "ignored": ignored,
                                    "latest_listen_at": scrobbles[-1].played_at_utc.isoformat()})
    if apply:
        recent.match(conn, _mode(conn), BACKUP_MATCH_LOOKBACK)
        health(conn)
    return stats


# ---------------------------------------------------------------------
# Vigilancia
# ---------------------------------------------------------------------

def report(conn: psycopg.Connection) -> dict[str, Any]:
    """Qué ha entrado desde el corte y qué ha visto Spotify que ListenBrainz no tiene."""
    if current_source(conn) != LISTENBRAINZ:
        raise RuntimeError("La fuente activa no es ListenBrainz.")
    since = source_since(conn)
    changed = datetime.fromisoformat(source_state(conn)["changed_at"])
    days = conn.execute(
        "select (played_at_utc at time zone 'Europe/Madrid')::date, count(*) from fact_scrobble "
        "where played_at_utc > %s group by 1 order by 1", (since,)).fetchall()
    runs, errors = conn.execute(
        "select count(*), count(*) filter (where status = 'error') from ingest_run "
        "where kind = 'incremental' and started_at >= %s", (changed,)).fetchone()
    last_error = conn.execute(
        "select started_at, error from ingest_run where status = 'error' and started_at >= %s "
        "order by run_id desc limit 1", (changed,)).fetchone()
    mode = _mode(conn)
    plays = conn.execute(
        """
        select r.played_at_utc, r.duration_ms, r.scrobble_id is not null,
               coalesce((select a.name || ' - ' || t.name from dim_track t join dim_artist a using (artist_key)
                          where t.spotify_track_id = r.spotify_track_id limit 1),
                        r.artist_match || ' - ' || r.track_match)
          from spotify_recent_play r where r.played_at_utc > %s order by r.played_at_utc
        """, (since,)).fetchall()
    plays = [(recent.estimated_start(p, d, mode), linked, name) for p, d, linked, name in plays]
    plays = [p for p in plays if p[0] > since]
    return {"since": since, "state": get_state(conn, STATE_KEY), "health": get_state(conn, HEALTH_KEY),
            "por_dia": days, "ejecuciones": runs, "errores": errors, "ultimo_error": last_error,
            "spotify": len(plays), "spotify_emparejadas": sum(1 for p in plays if p[1]),
            "solo_spotify": [(s, n) for s, linked, n in plays if not linked],
            "total": conn.execute("select count(*) from fact_scrobble").fetchone()[0]}
