"""Escuchas desde Spotify (decisión del 02/12/2026).

Desde el 01/12/2026 Last.fm exige una suscripción Pro para leer datos con su
API (error 33). Mientras la fuente activa sea Spotify, cada sincronización:

1. Pide las últimas 50 escuchas (``recent.capture``, 1 GET) y guarda las nuevas
   en ``spotify_recent_play``.
2. Empareja las que ya estaban como scrobble de Last.fm (``recent.match``).
3. Las que quedan sin pareja y empezaron DESPUÉS del corte se añaden a
   ``fact_scrobble`` y se enlazan con su fila de ``spotify_recent_play``, todo en
   la misma transacción: repetirlo nunca duplica.

Qué cambia respecto a Last.fm:
* Spotify marca el FINAL de la escucha; aquí se guarda el inicio estimado
  (final − duración), que es lo que guardaba Last.fm.
* Spotify suele omitir canciones que no se terminan; Last.fm contaba desde la
  mitad. Para vigilarlo: ``python -m sona_ingest report-spotify``.

El interruptor es ``ingest_state.listen_source`` (comando ``use-spotify``). No hay
vuelta automática a Last.fm: el incremental volvería a pedir las últimas 48 h y
duplicaría lo cargado desde Spotify (sus horas difieren unos segundos).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import psycopg

from . import recent
from .db import finish_run, get_state, set_state, start_run
from .lastfm import Scrobble
from .load import load_scrobbles
from .normalize import norm_safe
from .sources import SOURCE_KEY, SPOTIFY, source_state
from .spotify import SpotifyBlocked, SpotifyError, SpotifyFatalError, SpTrack, parse_track

log = logging.getLogger(__name__)

READ_SCOPE = "user-read-recently-played"


def spotify_since(conn: psycopg.Connection) -> datetime | None:
    """Desde cuándo las escuchas salen de Spotify; None = la fuente es Last.fm."""
    state = source_state(conn)
    return datetime.fromisoformat(state["since"]) if state.get("source") == SPOTIFY else None


def use_spotify(conn: psycopg.Connection) -> datetime:
    """Activa Spotify como fuente. El corte es el último scrobble guardado de
    Last.fm. Si ya estaba activa, conserva el corte."""
    since = spotify_since(conn)
    if since is None:
        since = conn.execute("select max(played_at_utc) from fact_scrobble").fetchone()[0]
        if since is None:
            raise RuntimeError("No hay escuchas: primero hace falta el backfill.")
        set_state(conn, SOURCE_KEY, {"source": "spotify", "since": since.astimezone(UTC).isoformat(),
                                     "changed_at": datetime.now(UTC).isoformat()})
    return since


def spotify_client(conn: psycopg.Connection) -> Any:
    """Cliente del servidor (claves del entorno o del Vault), con permiso de leer escuchas."""
    from .playlists import spotify_from_server
    return spotify_from_server(conn, READ_SCOPE)


# ---------------------------------------------------------------------
# De una escucha de Spotify a una pista de Sona
# ---------------------------------------------------------------------

def _exact(conn: psycopg.Connection, track: SpTrack) -> tuple[str, str] | None:
    """La pista con el mismo artista y título que daría Last.fm (nombres de Spotify)."""
    if not track.artists:
        return None
    return conn.execute(
        "select a.name, t.name from dim_track t join dim_artist a using (artist_key) "
        "where a.name_norm = %s and t.name_norm = %s",
        (norm_safe(track.artists[0].name), norm_safe(track.name)),
    ).fetchone()


def _by_id(conn: psycopg.Connection, spotify_id: str) -> tuple[str, str, str | None] | None:
    """La pista que ya tiene ese ID (si hay varias, la más escuchada) y su último álbum."""
    return conn.execute(
        """
        select a.name, t.name,
               (select al.name from fact_scrobble f join dim_album al using (album_key)
                 where f.track_key = t.track_key order by f.played_at_utc desc limit 1)
          from dim_track t join dim_artist a using (artist_key)
         where t.spotify_track_id = %s
         order by (select count(*) from fact_scrobble f where f.track_key = t.track_key) desc, t.track_key
         limit 1
        """,
        (spotify_id,),
    ).fetchone()


def to_scrobble(conn: psycopg.Connection, start: datetime, spotify_id: str, track: SpTrack | None) -> Scrobble | None:
    """Scrobble con los nombres que ya usa Sona, para no partir una pista en dos.

    Orden: mismo artista y título exactos → mismo ID de Spotify → pista nueva con
    los nombres de Spotify. Sin datos de la pista ni ID conocido, None.
    """
    album = track.album.name if track else None
    cover = track.album.cover_url if track else None
    names = _exact(conn, track) if track else None
    if names is None:
        known = _by_id(conn, spotify_id)
        if known:
            names, album = known[:2], album or known[2]
        elif track and track.artists:
            names = (track.artists[0].name, track.name)
        else:
            return None
    artist, title = names
    return Scrobble(start.replace(microsecond=0), artist, None, title, None, album, None, cover)


def load_pending(conn: psycopg.Connection, since: datetime, mode: str, fresh: dict[str, SpTrack],
                 fetch: Callable[[str], SpTrack | None]) -> int:
    """Añade como scrobbles las escuchas de Spotify posteriores al corte que no tienen pareja."""
    pending = conn.execute(
        "select played_at_utc, duration_ms, spotify_track_id from spotify_recent_play "
        "where scrobble_id is null and played_at_utc > %s order by played_at_utc", (since,),
    ).fetchall()
    ready: list[tuple[datetime, Scrobble]] = []
    for played_at, duration_ms, spotify_id in pending:
        start = recent.estimated_start(played_at, duration_ms, mode)
        if start <= since:
            continue          # empezó antes del corte: es terreno de Last.fm
        scrobble = to_scrobble(conn, start, spotify_id, fresh.get(spotify_id))
        if scrobble is None:  # ni en la respuesta ni con ID conocido: 1 GET
            track = fetch(spotify_id)
            scrobble = to_scrobble(conn, start, spotify_id, track) if track else None
        if scrobble is not None:
            ready.append((played_at, scrobble))
    if not ready:
        return 0

    with conn.transaction():
        inserted = load_scrobbles(conn, [s for _, s in ready])
        for played_at, s in ready:
            conn.execute(
                """
                update spotify_recent_play r set scrobble_id = f.scrobble_id, diff_s = 0
                  from fact_scrobble f
                  join dim_track t using (track_key)
                  join dim_artist a on a.artist_key = t.artist_key
                 where r.played_at_utc = %s and f.played_at_utc = %s
                   and t.name_norm = %s and a.name_norm = %s
                   and not exists (select 1 from spotify_recent_play x where x.scrobble_id = f.scrobble_id)
                """,
                (played_at, s.played_at_utc, norm_safe(s.track_name), norm_safe(s.artist_name)),
            )
    return inserted


# ---------------------------------------------------------------------
# Sincronización
# ---------------------------------------------------------------------

def run_spotify_incremental(conn: psycopg.Connection, client_factory: Callable[[psycopg.Connection], Any]) -> int:
    """Carga las escuchas nuevas de Spotify. Devuelve cuántas se han añadido."""
    from .enrich import SPOTIFY_PAUSE_KEY, BudgetExhausted, GetBudget, spotify_blocked_until

    since = spotify_since(conn)
    if since is None:
        raise RuntimeError("La fuente activa no es Spotify.")
    run_id = start_run(conn, "incremental", since, datetime.now(UTC).replace(microsecond=0))
    read = 0
    try:
        if get_state(conn, SPOTIFY_PAUSE_KEY):
            raise RuntimeError("Spotify está en pausa (spotify-resume para reanudar).")
        if until := spotify_blocked_until(conn):
            raise RuntimeError(f"Spotify pide esperar hasta {until.isoformat()}.")

        gets = GetBudget(conn)
        client = client_factory(conn)

        def consume() -> None:
            gets.consume(reserved=True)

        def fetch(spotify_id: str) -> SpTrack | None:
            try:
                consume()
                return parse_track(client.get(f"/tracks/{spotify_id}"))
            except BudgetExhausted:
                return None   # se intentará en la siguiente sincronización
            except (SpotifyError, SpotifyFatalError) as exc:
                log.warning("Spotify · no se pudo leer la pista de una escucha (%s).", type(exc).__name__)
                return None

        try:
            read, fresh = recent.capture(conn, client, consume)
            mode = (get_state(conn, recent.CALIBRATION_KEY) or {}).get("mode", "end")
            recent.match(conn, mode)
            inserted = load_pending(conn, since, mode, fresh, fetch)
        except SpotifyBlocked as exc:
            gets.exhaust_until(exc.until)   # cuota agotada: no insistir antes de tiempo
            raise
        finish_run(conn, run_id, "ok", read, inserted)
    except Exception as exc:
        # Solo el tipo y los mensajes propios: los de red pueden llevar URLs
        detail = str(exc)[:300] if isinstance(exc, (RuntimeError, BudgetExhausted, SpotifyBlocked)) else ""
        finish_run(conn, run_id, "error", read, 0, f"Spotify: {type(exc).__name__} {detail}".strip())
        raise
    log.info("Spotify: %d escuchas nuevas capturadas, %d añadidas.", read, inserted)
    return inserted


# ---------------------------------------------------------------------
# Vigilancia
# ---------------------------------------------------------------------

def report(conn: psycopg.Connection) -> dict[str, Any]:
    """Qué ha entrado desde el corte y dónde podría faltar algo."""
    since = spotify_since(conn)
    if since is None:
        raise RuntimeError("La fuente activa no es Spotify.")
    changed = datetime.fromisoformat(get_state(conn, SOURCE_KEY)["changed_at"])
    runs, gaps = conn.execute(
        "select count(*), count(*) filter (where full_page) from spotify_recent_run where run_at >= %s", (changed,)
    ).fetchone()
    longest = conn.execute(
        "select max(run_at - prev) from (select run_at, lag(run_at) over (order by run_at) prev "
        "from spotify_recent_run where run_at >= %s) x", (changed,)
    ).fetchone()[0]
    errors = conn.execute(
        "select count(*) from ingest_run where status = 'error' and started_at >= %s", (changed,)).fetchone()[0]
    days = conn.execute(
        "select (played_at_utc at time zone 'Europe/Madrid')::date, count(*) from fact_scrobble "
        "where played_at_utc > %s group by 1 order by 1", (since,)).fetchall()
    waiting = conn.execute(
        "select count(*) from spotify_recent_play where scrobble_id is null "
        "and played_at_utc - coalesce(duration_ms, 0) * interval '1 millisecond' > %s", (since,)).fetchone()[0]
    total = conn.execute("select count(*) from fact_scrobble").fetchone()[0]
    return {"since": since, "capturas": runs, "posibles_huecos": gaps, "mayor_espera": longest,
            "errores": errors, "por_dia": days, "sin_cargar": waiting, "total": total}
