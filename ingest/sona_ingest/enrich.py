"""Enriquecimiento progresivo: Spotify (IDs, imágenes, portadas, duración,
géneros) y Last.fm (tags y oyentes globales).

Ideas clave:
* **Cola** (``enrichment_task``): una tarea por entidad y fuente. Lo que
  está ``done`` nunca se vuelve a pedir: es la caché.
* **Prioridad** calculada al vuelo por nº de escuchas. Primero las pistas
  con 2 o más escuchas; la cola larga (1 escucha) después.
* **Límites** por ejecución: nº máximo de peticiones a Spotify
  (--max-requests) y minutos (--max-minutes). Lo que no cabe queda pendiente
  para la siguiente ejecución.
* **Bloqueo**: si Spotify responde 429 con una espera larga, se guarda
  ``spotify_bloqueado_hasta`` en ``ingest_state`` y ninguna ejecución (ni
  el cron) vuelve a llamar a Spotify antes de esa hora.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import psycopg

from .db import get_state, set_state
from .lastfm import LastfmClient, LastfmError
from .normalize import norm_match, norm_safe
from .spotify import (
    SpAlbum,
    SpArtist,
    SpotifyAuthError,
    SpotifyBlocked,
    SpotifyClient,
    SpotifyError,
    SpotifyFatalError,
    SpTrack,
    pick_artist,
    pick_track,
)
from .tags import GENRES_LOCK_ID, load_exclusions, rebuild_genres, select_tags

log = logging.getLogger(__name__)

SPOTIFY_BLOCK_KEY = "spotify_bloqueado_hasta"
# Pausa manual de Spotify (sin fecha de fin): mientras exista, ninguna
# ejecución (ni el cron) llama a Spotify. Se quita con 'spotify-resume'.
SPOTIFY_PAUSE_KEY = "spotify_pausado"
# Observaciones de la cuota: cuántas búsquedas se hicieron en una ejecución
# hasta el primer 429 y qué Retry-After llegó. Sirve para fijar el
# presupuesto diario de búsquedas. Se guardan las últimas 20.
SPOTIFY_QUOTA_KEY = "spotify_cuota_observada"
# Tras un 401/403 (error de configuración) se bloquea Spotify este tiempo,
# para que el cron no repita el mismo error cada hora.
FATAL_BLOCK_HOURS = 6
MAX_ATTEMPTS = 5          # tras 5 errores seguidos, la tarea se deja en 'error'
ARTIST_SHARE = 0.3        # parte del presupuesto de Spotify reservada a artistas
BATCH = 50                # tareas que se leen de la cola de cada vez
PROGRESS_EVERY = 50       # una línea de progreso cada 50 entidades
MAX_CONSECUTIVE_ERRORS = 10  # cortacircuitos: tantos errores seguidos = algo general va mal
ALBUM_TYPES = {"album", "single", "compilation"}


class TooManyErrors(Exception):
    """Muchos errores seguidos: se para la ejecución para no gastar cuota en balde."""


# ---------------------------------------------------------------------
# Progreso en pantalla
# ---------------------------------------------------------------------

def _fmt_duration(seconds: float) -> str:
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds} s"
    if seconds < 3600:
        return f"{seconds // 60} min {seconds % 60:02d} s"
    return f"{seconds // 3600} h {seconds % 3600 // 60:02d} min"


class Progress:
    """Cuenta lo procesado en una fase y escribe una línea cada PROGRESS_EVERY.

    El tiempo estimado se calcula con el ritmo real de esta ejecución y lo que
    falta: el mínimo entre lo pendiente en cola y lo que queda de presupuesto.
    """

    def __init__(self, label: str, pending: int, client: SpotifyClient | None = None,
                 stop_at_requests: int | None = None):
        self.label = label
        self.pending = pending
        self.client = client
        self.stop_at = stop_at_requests
        self.started = time.monotonic()
        self.requests_at_start = client.requests_made if client else 0
        self.processed = 0
        self.done = self.not_found = self.errors = self.skipped = 0
        self.consecutive_errors = 0

    def record(self, outcome: str) -> None:
        self.processed += 1
        if outcome == "error":
            self.errors += 1
            self.consecutive_errors += 1
            if self.consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                self.log_line()
                raise TooManyErrors(f"{MAX_CONSECUTIVE_ERRORS} errores seguidos en {self.label}")
        else:
            self.consecutive_errors = 0
            if outcome == "done":
                self.done += 1
            elif outcome == "not_found":
                self.not_found += 1
            else:
                self.skipped += 1
        if self.processed % PROGRESS_EVERY == 0:
            self.log_line()

    def _remaining(self) -> int:
        remaining = max(self.pending - self.processed, 0)
        if self.client and self.stop_at is not None:
            remaining = min(remaining, max(self.stop_at - self.client.requests_made, 0))
        return remaining

    def log_line(self) -> None:
        elapsed = time.monotonic() - self.started
        rate = self.processed / elapsed if elapsed > 0 else 0
        eta = _fmt_duration(self._remaining() / rate) if rate > 0 else "?"
        requests = f" · {self.client.requests_made - self.requests_at_start} peticiones" if self.client else ""
        log.info("  %s: %d procesados · %d hechos · %d sin coincidencia · %d errores%s · %s · faltan ~%s",
                 self.label, self.processed, self.done, self.not_found, self.errors, requests,
                 _fmt_duration(elapsed), eta)

    def finish(self) -> None:
        if self.processed and self.processed % PROGRESS_EVERY:
            self.log_line()


def _count_eligible(conn: psycopg.Connection, source: str, entity_type: str) -> int:
    return conn.execute(
        f"select count(*) from enrichment_task q where q.source = %(source)s and q.entity_type = %(type)s and {_ELIGIBLE}",
        {"source": source, "type": entity_type, "max_attempts": MAX_ATTEMPTS},
    ).fetchone()[0]

# Tarea "elegible": pendiente, o con error y ya le toca reintentar.
_ELIGIBLE = """(q.status = 'pending'
     or (q.status = 'error' and q.attempts < %(max_attempts)s
         and (q.next_attempt_at is null or q.next_attempt_at <= now())))"""


# ---------------------------------------------------------------------
# Límites de una ejecución
# ---------------------------------------------------------------------

@dataclass
class Limits:
    max_requests: int | None = None    # solo Spotify
    max_minutes: float | None = None

    def __post_init__(self):
        self._deadline = time.monotonic() + self.max_minutes * 60 if self.max_minutes else None

    def time_left(self) -> bool:
        return self._deadline is None or time.monotonic() < self._deadline


# ---------------------------------------------------------------------
# Cola
# ---------------------------------------------------------------------

def sync_tasks(conn: psycopg.Connection) -> int:
    """Crea las tareas que falten (p. ej. pistas y artistas nuevos del incremental)."""
    cur = conn.execute(
        """
        insert into enrichment_task (entity_type, entity_key, source)
        select 'track',  track_key,  'spotify' from dim_track
        union all
        select 'artist', artist_key, 'spotify' from dim_artist
        union all
        select 'artist', artist_key, 'lastfm'  from dim_artist
        on conflict do nothing
        """
    )
    return cur.rowcount


def mark_task(conn: psycopg.Connection, entity_type: str, key: int, source: str,
              status: str, error: str | None = None) -> None:
    if status == "error":
        # Reintento con espera creciente: 2 h, 4 h, 8 h…
        conn.execute(
            """
            update enrichment_task
               set status = 'error', attempts = attempts + 1, last_error = %s, updated_at = now(),
                   next_attempt_at = now() + interval '1 hour' * power(2, attempts + 1)
             where entity_type = %s and entity_key = %s and source = %s
            """,
            (error[:1000] if error else None, entity_type, key, source),
        )
    else:
        conn.execute(
            """
            update enrichment_task
               set status = %s, last_error = %s, updated_at = now(), next_attempt_at = null
             where entity_type = %s and entity_key = %s and source = %s
            """,
            (status, error, entity_type, key, source),
        )


# ---------------------------------------------------------------------
# Refresh token de Spotify (rotación)
# ---------------------------------------------------------------------

def save_refresh_token(conn: psycopg.Connection, token: str) -> None:
    conn.execute(
        """
        insert into spotify_token (id, refresh_token) values (1, %s)
        on conflict (id) do update set refresh_token = excluded.refresh_token, updated_at = now()
        """,
        (token,),
    )


def make_spotify_client(conn: psycopg.Connection, client_id: str, client_secret: str,
                        env_refresh_token: str) -> SpotifyClient:
    """Crea el cliente usando el refresh token de la base si existe (el más
    reciente tras una rotación) y, si ese falla, el del .env / secret."""
    row = conn.execute("select refresh_token from spotify_token where id = 1").fetchone()
    candidates = [t for t in dict.fromkeys([row[0] if row else None, env_refresh_token]) if t]

    last_error: Exception | None = None
    for token in candidates:
        client = SpotifyClient(client_id, client_secret, token,
                               on_new_refresh_token=lambda t: save_refresh_token(conn, t))
        try:
            client.refresh_access_token()
        except SpotifyAuthError as exc:
            last_error = exc
            continue
        if not row or row[0] != client.refresh_token:
            save_refresh_token(conn, client.refresh_token)
        return client
    raise SpotifyAuthError(
        f"{last_error}. Vuelve a ejecutar 'python -m sona_ingest spotify-auth' y actualiza el secret."
    )


# ---------------------------------------------------------------------
# Spotify · pistas
# ---------------------------------------------------------------------

def _next_tracks(conn: psycopg.Connection, limit: int) -> list[tuple]:
    return conn.execute(
        f"""
        with plays as (
            select f.track_key, count(*) as n
              from enrichment_task q
              join fact_scrobble f on f.track_key = q.entity_key
             where q.entity_type = 'track' and q.source = 'spotify' and {_ELIGIBLE}
             group by f.track_key
        )
        select t.track_key, t.name_match, a.artist_key, a.name_match, p.n,
               c.spotify_id, coalesce(c.skip, false)
          from plays p
          join dim_track  t on t.track_key = p.track_key
          join dim_artist a on a.artist_key = t.artist_key
          left join name_correction c on c.entity_type = 'track' and c.entity_key = t.track_key
         order by (p.n >= 2) desc, p.n desc, t.track_key
         limit %(limit)s
        """,
        {"max_attempts": MAX_ATTEMPTS, "limit": limit},
    ).fetchall()


def _apply_album(conn: psycopg.Connection, track_key: int, album: SpAlbum) -> None:
    """Completa los álbumes de Last.fm de esta pista cuyo nombre coincide con
    el álbum de Spotify (si no coincide, p. ej. single vs. álbum, no se toca)."""
    album_artist = ", ".join(a.name for a in album.artists) or None
    conn.execute(
        """
        update dim_album al
           set spotify_album_id       = %(id)s,
               album_type             = %(type)s,
               album_artist_name      = %(artist)s,
               release_date           = %(date)s,
               release_date_precision = %(precision)s,
               cover_url              = coalesce(%(cover)s, al.cover_url),
               total_tracks           = %(total)s,
               enrichment_status      = 'done',
               updated_at             = now()
         where al.spotify_album_id is null
           and al.name_match = %(name_match)s
           and al.album_key in (select distinct album_key from fact_scrobble where track_key = %(track_key)s)
        """,
        {
            "id": album.id,
            "type": album.album_type if album.album_type in ALBUM_TYPES else None,
            "artist": album_artist,
            "date": album.release_date,
            "precision": album.release_date_precision if album.release_date_precision in ("year", "month", "day") else None,
            "cover": album.cover_url,
            "total": album.total_tracks,
            "name_match": norm_match(album.name),
            "track_key": track_key,
        },
    )


def _apply_track(conn: psycopg.Connection, track_key: int, artist_key: int, artist_match: str, sp: SpTrack) -> None:
    with conn.transaction():
        conn.execute(
            """
            update dim_track
               set spotify_track_id = %s, duration_ms = %s, explicit = %s,
                   enrichment_status = 'done', updated_at = now()
             where track_key = %s
            """,
            (sp.id, sp.duration_ms, sp.explicit, track_key),
        )
        # El ID de Spotify del artista sale gratis de la pista.
        sp_artist = next((a for a in sp.artists if norm_match(a.name) == artist_match), None)
        if sp_artist:
            conn.execute(
                "update dim_artist set spotify_artist_id = %s, updated_at = now() "
                "where artist_key = %s and spotify_artist_id is null",
                (sp_artist.id, artist_key),
            )
        _apply_album(conn, track_key, sp.album)
        mark_task(conn, "track", track_key, "spotify", "done")


def _set_status(conn: psycopg.Connection, table: str, key_col: str, key: int, status: str) -> None:
    conn.execute(f"update {table} set enrichment_status = %s, updated_at = now() where {key_col} = %s", (status, key))


def enrich_spotify_tracks(conn: psycopg.Connection, client: SpotifyClient, limits: Limits,
                          stop_at_requests: int | None, counters: dict[str, int]) -> None:
    def can_continue() -> bool:
        return limits.time_left() and (stop_at_requests is None or client.requests_made < stop_at_requests)

    if not can_continue():
        return
    pending = _count_eligible(conn, "spotify", "track")
    if not pending:
        return
    progress = Progress("Spotify · pistas", pending, client, stop_at_requests)
    try:
        _enrich_spotify_tracks_loop(conn, client, can_continue, counters, progress)
    finally:
        progress.finish()


def _enrich_spotify_tracks_loop(conn, client, can_continue, counters, progress: Progress) -> None:
    while can_continue():
        batch = _next_tracks(conn, BATCH)
        if not batch:
            return
        for track_key, track_match, artist_key, artist_match, plays, forced_id, skip in batch:
            if not can_continue():
                return
            if skip:
                mark_task(conn, "track", track_key, "spotify", "skipped")
                progress.record("skipped")
                continue
            # Álbumes con los que escuchas esta pista (para preferir esa edición)
            album_matches = [r[0] for r in conn.execute(
                "select distinct al.name_match from fact_scrobble f join dim_album al on al.album_key = f.album_key "
                "where f.track_key = %s", (track_key,))]
            try:
                if forced_id:
                    sp = client.track(forced_id)
                else:
                    sp = pick_track(client.search_tracks(track_match, artist_match),
                                    track_match, artist_match, album_matches)
            except SpotifyError as exc:
                if exc.status == 404:
                    with conn.transaction():
                        mark_task(conn, "track", track_key, "spotify", "not_found", "ID forzado inexistente")
                        _set_status(conn, "dim_track", "track_key", track_key, "not_found")
                    counters["not_found"] += 1
                    progress.record("not_found")
                else:
                    mark_task(conn, "track", track_key, "spotify", "error", str(exc))
                    counters["error"] += 1
                    progress.record("error")
                continue

            if sp is None:
                with conn.transaction():
                    mark_task(conn, "track", track_key, "spotify", "not_found")
                    _set_status(conn, "dim_track", "track_key", track_key, "not_found")
                counters["not_found"] += 1
                progress.record("not_found")
            else:
                _apply_track(conn, track_key, artist_key, artist_match, sp)
                counters["done"] += 1
                progress.record("done")


# ---------------------------------------------------------------------
# Spotify · artistas
# ---------------------------------------------------------------------

def _next_artists(conn: psycopg.Connection, limit: int) -> list[tuple]:
    """Artistas pendientes, por escuchas. Un artista sin ID de Spotify espera
    a que se procesen sus pistas con 2+ escuchas: el ID que llega a través de
    una pista es más fiable que buscar el artista por su nombre."""
    return conn.execute(
        f"""
        with track_plays as (
            select track_key, count(*) as n from fact_scrobble group by 1
        ),
        waiting as (
            select distinct t.artist_key
              from enrichment_task qt
              join dim_track t on t.track_key = qt.entity_key
              join track_plays tp on tp.track_key = t.track_key
             where qt.entity_type = 'track' and qt.source = 'spotify' and tp.n >= 2
               and (qt.status = 'pending' or (qt.status = 'error' and qt.attempts < %(max_attempts)s))
        ),
        artist_plays as (
            select artist_key, count(*) as n from fact_scrobble group by 1
        )
        select a.artist_key, a.name_match, coalesce(c.spotify_id, a.spotify_artist_id), coalesce(c.skip, false)
          from enrichment_task q
          join dim_artist a on a.artist_key = q.entity_key
          join artist_plays ap on ap.artist_key = a.artist_key
          left join name_correction c on c.entity_type = 'artist' and c.entity_key = a.artist_key
         where q.entity_type = 'artist' and q.source = 'spotify' and {_ELIGIBLE}
           and (a.spotify_artist_id is not null or c.entity_key is not null
                or a.artist_key not in (select artist_key from waiting))
         order by ap.n desc, a.artist_key
         limit %(limit)s
        """,
        {"max_attempts": MAX_ATTEMPTS, "limit": limit},
    ).fetchall()


def _upsert_genres(conn: psycopg.Connection, artist_key: int, genres: list[str], source: str) -> None:
    conn.execute("delete from bridge_artist_genre where artist_key = %s and source = %s", (artist_key, source))
    for name in dict.fromkeys(g for g in (norm_safe(x) for x in genres) if g):
        genre_key = conn.execute(
            "insert into dim_genre (name) values (%s) on conflict (name) do update set name = excluded.name "
            "returning genre_key",
            (name,),
        ).fetchone()[0]
        conn.execute(
            "insert into bridge_artist_genre (artist_key, genre_key, source) values (%s, %s, %s) "
            "on conflict do nothing",
            (artist_key, genre_key, source),
        )


def _apply_artist(conn: psycopg.Connection, artist_key: int, sp: SpArtist) -> None:
    with conn.transaction():
        # Mismo lock que rebuild_genres (Last.fm): evita que el recálculo de
        # géneros borre un género que esta transacción está usando.
        conn.execute("select pg_advisory_xact_lock(%s)", (GENRES_LOCK_ID,))
        conn.execute(
            """
            update dim_artist
               set spotify_artist_id = %s, image_url = %s,
                   enrichment_status = 'done', updated_at = now()
             where artist_key = %s
            """,
            (sp.id, sp.image_url, artist_key),
        )
        _upsert_genres(conn, artist_key, sp.genres, "spotify")
        mark_task(conn, "artist", artist_key, "spotify", "done")


def enrich_spotify_artists(conn: psycopg.Connection, client: SpotifyClient, limits: Limits,
                           stop_at_requests: int | None, counters: dict[str, int]) -> None:
    def can_continue() -> bool:
        return limits.time_left() and (stop_at_requests is None or client.requests_made < stop_at_requests)

    if not can_continue():
        return
    # Ojo: no todos los pendientes son elegibles ya (los que esperan a sus
    # pistas); la estimación es orientativa.
    pending = _count_eligible(conn, "spotify", "artist")
    if not pending:
        return
    progress = Progress("Spotify · artistas", pending, client, stop_at_requests)
    try:
        _enrich_spotify_artists_loop(conn, client, can_continue, counters, progress)
    finally:
        progress.finish()


def _enrich_spotify_artists_loop(conn, client, can_continue, counters, progress: Progress) -> None:
    while can_continue():
        batch = _next_artists(conn, BATCH)
        if not batch:
            return
        for artist_key, artist_match, spotify_id, skip in batch:
            if not can_continue():
                return
            if skip:
                mark_task(conn, "artist", artist_key, "spotify", "skipped")
                progress.record("skipped")
                continue
            try:
                sp = client.artist(spotify_id) if spotify_id else pick_artist(client.search_artists(artist_match), artist_match)
            except SpotifyError as exc:
                if exc.status == 404:
                    sp = None
                else:
                    mark_task(conn, "artist", artist_key, "spotify", "error", str(exc))
                    counters["error"] += 1
                    progress.record("error")
                    continue
            if sp is None:
                with conn.transaction():
                    mark_task(conn, "artist", artist_key, "spotify", "not_found")
                    _set_status(conn, "dim_artist", "artist_key", artist_key, "not_found")
                counters["not_found"] += 1
                progress.record("not_found")
            else:
                _apply_artist(conn, artist_key, sp)
                counters["done"] += 1
                progress.record("done")


# ---------------------------------------------------------------------
# Spotify · ejecución completa
# ---------------------------------------------------------------------

def spotify_blocked_until(conn: psycopg.Connection) -> datetime | None:
    state = get_state(conn, SPOTIFY_BLOCK_KEY)
    if state and state.get("until"):
        until = datetime.fromisoformat(state["until"])
        if until > datetime.now(UTC):
            return until
    return None


def run_spotify(conn: psycopg.Connection, client_factory, limits: Limits) -> dict[str, int]:
    """Una ejecución de enriquecimiento con Spotify, dentro de los límites."""
    counters = {"done": 0, "not_found": 0, "error": 0, "requests": 0}

    pause = get_state(conn, SPOTIFY_PAUSE_KEY)
    if pause:
        log.warning("Spotify en pausa (%s). No se le llama. Para reanudar: python -m sona_ingest spotify-resume",
                    pause.get("reason", "sin motivo"))
        return counters
    until = spotify_blocked_until(conn)
    if until:
        log.warning("Spotify bloqueado hasta %s. No se le llama en esta ejecución.",
                    until.astimezone().strftime("%d/%m %H:%M"))
        return counters

    sync_tasks(conn)
    max_req = limits.max_requests
    log.info("Spotify · en cola: %s pistas y %s artistas pendientes · presupuesto: %s peticiones%s",
             _fmt_int(_count_eligible(conn, "spotify", "track")),
             _fmt_int(_count_eligible(conn, "spotify", "artist")),
             _fmt_int(max_req) if max_req is not None else "sin límite",
             f" · máx. {limits.max_minutes:g} min" if limits.max_minutes else "")
    client: SpotifyClient = client_factory()
    # Reparto del presupuesto: pistas (70 %) → artistas (lo que sobre) → pistas otra vez.
    track_share = None if max_req is None else max_req - int(max_req * ARTIST_SHARE)

    try:
        enrich_spotify_tracks(conn, client, limits, track_share, counters)
        enrich_spotify_artists(conn, client, limits, max_req, counters)
        enrich_spotify_tracks(conn, client, limits, max_req, counters)
    except SpotifyBlocked as exc:
        set_state(conn, SPOTIFY_BLOCK_KEY, {"until": exc.until.isoformat(), "retry_after_s": exc.retry_after_s,
                                            "path": exc.path, "reason": exc.reason})
        _record_quota(conn, client, exc)
        log.warning("Spotify pide esperar %d s: bloqueado hasta %s. Lo pendiente queda para después.",
                    exc.retry_after_s, exc.until.astimezone().strftime("%d/%m %H:%M"))
    except SpotifyFatalError as exc:
        # La tarea en curso NO se marca como error: el problema no es suyo.
        until = datetime.now(UTC) + timedelta(hours=FATAL_BLOCK_HOURS)
        set_state(conn, SPOTIFY_BLOCK_KEY, {"until": until.isoformat(), "reason": str(exc)[:300]})
        log.error("Parando Spotify: %s. Bloqueado %d h. Revisa la configuración (scopes / permisos de la app).",
                  exc, FATAL_BLOCK_HOURS)
        raise
    except TooManyErrors as exc:
        log.error("Parando Spotify: %s. Mira 'last_error' en enrichment_task.", exc)
        raise
    finally:
        counters["requests"] = client.requests_made
    return counters


def _record_quota(conn: psycopg.Connection, client: SpotifyClient, exc: SpotifyBlocked) -> None:
    """Apunta cuántas peticiones/búsquedas llevaba esta ejecución al primer 429."""
    state = get_state(conn, SPOTIFY_QUOTA_KEY) or {"observaciones": []}
    obs = {
        "at": datetime.now(UTC).isoformat(),
        "path": exc.path,
        "reason": exc.reason,
        "retry_after_s": exc.retry_after_s,
        "busquedas_hasta_429": client.search_requests,
        "peticiones_hasta_429": client.requests_made,
        "primera_busqueda_at": client.first_search_at.isoformat() if client.first_search_at else None,
    }
    state["observaciones"] = (state["observaciones"] + [obs])[-20:]
    set_state(conn, SPOTIFY_QUOTA_KEY, state)
    log.warning("Cuota: %d búsquedas (%d peticiones en total) hasta el 429 en %s · Retry-After %d s · %s",
                client.search_requests, client.requests_made, exc.path, exc.retry_after_s, exc.reason or "-")


def _fmt_int(n: int) -> str:
    return f"{n:,}".replace(",", ".")


# ---------------------------------------------------------------------
# Last.fm · tags y oyentes
# ---------------------------------------------------------------------

def _next_lastfm_artists(conn: psycopg.Connection, limit: int) -> list[tuple]:
    return conn.execute(
        f"""
        with artist_plays as (select artist_key, count(*) as n from fact_scrobble group by 1)
        select a.artist_key, a.name
          from enrichment_task q
          join dim_artist a on a.artist_key = q.entity_key
          join artist_plays ap on ap.artist_key = a.artist_key
         where q.entity_type = 'artist' and q.source = 'lastfm' and {_ELIGIBLE}
         order by ap.n desc, a.artist_key
         limit %(limit)s
        """,
        {"max_attempts": MAX_ATTEMPTS, "limit": limit},
    ).fetchall()


def run_lastfm(conn: psycopg.Connection, client: LastfmClient, limits: Limits) -> dict[str, int]:
    counters = {"done": 0, "not_found": 0, "error": 0}
    sync_tasks(conn)
    pending = _count_eligible(conn, "lastfm", "artist")
    log.info("Last.fm · en cola: %s artistas pendientes (2 llamadas por artista)%s",
             _fmt_int(pending), f" · máx. {limits.max_minutes:g} min" if limits.max_minutes else "")
    progress = Progress("Last.fm · artistas", pending)
    try:
        _run_lastfm_loop(conn, client, limits, counters, progress)
    except TooManyErrors as exc:
        log.error("Parando Last.fm: %s. Mira 'last_error' en enrichment_task.", exc)
        raise
    finally:
        progress.finish()
        # Aunque se corte a medias, lo ya guardado se refleja en los géneros.
        if counters["done"]:
            relations = rebuild_genres(conn, load_exclusions())
            log.info("Géneros de Last.fm recalculados: %d relaciones artista–género.", relations)
    return counters


def _run_lastfm_loop(conn, client: LastfmClient, limits: Limits, counters: dict[str, int],
                     progress: Progress) -> None:
    while limits.time_left():
        batch = _next_lastfm_artists(conn, BATCH)
        if not batch:
            break
        for artist_key, name in batch:
            if not limits.time_left():
                break
            try:
                tags = select_tags(client.artist_top_tags(name))
                listeners = client.artist_listeners(name)
            except LastfmError as exc:
                if exc.code == 6:  # "artist not found"
                    mark_task(conn, "artist", artist_key, "lastfm", "not_found")
                    counters["not_found"] += 1
                    progress.record("not_found")
                else:
                    mark_task(conn, "artist", artist_key, "lastfm", "error", str(exc))
                    counters["error"] += 1
                    progress.record("error")
                continue
            with conn.transaction():
                conn.execute("delete from lastfm_artist_tag where artist_key = %s", (artist_key,))
                with conn.cursor() as cur:
                    cur.executemany(
                        "insert into lastfm_artist_tag (artist_key, tag, weight) values (%s, %s, %s)",
                        [(artist_key, tag, weight) for tag, weight in tags],
                    )
                conn.execute("update dim_artist set lastfm_listeners = %s, updated_at = now() where artist_key = %s",
                             (listeners, artist_key))
                mark_task(conn, "artist", artist_key, "lastfm", "done")
            counters["done"] += 1
            progress.record("done")


# ---------------------------------------------------------------------
# Resumen del estado de la cola
# ---------------------------------------------------------------------

def queue_summary(conn: psycopg.Connection) -> list[tuple]:
    return conn.execute(
        """
        select source, entity_type, status, count(*)
          from enrichment_task group by 1, 2, 3 order by 1, 2, 3
        """
    ).fetchall()
