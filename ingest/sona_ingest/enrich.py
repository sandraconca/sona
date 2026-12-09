"""Enriquecimiento progresivo: Spotify (IDs, imágenes, portadas, duración,
géneros) y Last.fm (tags y oyentes globales).

Ideas clave:
* **Cola** (``enrichment_task``): una tarea por entidad y fuente. Lo que
  está ``done`` nunca se vuelve a pedir: es la caché.
* **Dos presupuestos independientes** (cron + tandas manuales), cada uno
  por ventana de 24 h contada desde la primera petición, como en Spotify:
    - búsquedas (/search): ~700 → usamos 690, con el 10 % reservado a pistas
      escuchadas en los últimos 14 días;
    - GET (/tracks/{id}, /artists/{id} y recently-played, cuota común): ~600 → usamos 590,
      con 130 reservados a recently-played (la sincronización lo pide cada 15 min).
  Un 429 de un tipo agota solo su presupuesto; el otro sigue.
* **Orden** de gasto en cada ejecución:
    1-4. Pistas SIN ID (las nuevas del incremental): búsqueda por nombre.
         Recientes (reserva) → 2+ escuchas → una por artista sin ID → resto.
    5.   Completar por ID pistas y artistas que ya tienen ID, repartiendo la
         ejecución entre ambos según lo pendiente; primero lo escuchado en
         los últimos 30 días y después por escuchas totales: primero una
         búsqueda VALIDADA POR ID (se acepta solo si el resultado trae ese
         mismo ID); si no aparece, GET por ID.
* **Artistas: nunca se aceptan por nombre.** Su ID sale de enriquecer una de
  sus pistas (y solo si el nombre coincide con un artista de esa pista).
* **Límites** por ejecución: --max-searches, --max-gets, --max-requests y --max-minutes.
* **Bloqueos**: un 429 en /search o en GET agota su presupuesto hasta la hora
  que diga Spotify. Un 429 en otro endpoint, o un 401/403, bloquea Spotify
  entero (``spotify_bloqueado_hasta``).
"""

from __future__ import annotations

import csv
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg

from .config import REPO_ROOT
from .db import get_state, set_state
from .lastfm import LastfmClient, LastfmError
from .macro import rebuild_macros
from . import recent
from .normalize import norm_match, norm_query, norm_safe, split_collab
from .spotify import (
    SpAlbum,
    SpArtist,
    SpotifyAuthError,
    SpotifyBlocked,
    SpotifyClient,
    SpotifyError,
    SpotifyFatalError,
    SpTrack,
    pick_track,
)
from .tags import GENRES_LOCK_ID, load_exclusions, load_synonyms, rebuild_genres, select_tags

log = logging.getLogger(__name__)

SPOTIFY_BLOCK_KEY = "spotify_bloqueado_hasta"
# Pausa manual de Spotify (sin fecha de fin): mientras exista, ninguna
# ejecución (ni el cron) llama a Spotify. Se quita con 'spotify-resume'.
SPOTIFY_PAUSE_KEY = "spotify_pausado"
# Observaciones de la cuota: cuántas búsquedas se hicieron en una ejecución
# hasta el primer 429 y qué Retry-After llegó. Se guardan las últimas 20.
SPOTIFY_QUOTA_KEY = "spotify_cuota_observada"
# Presupuesto de búsquedas compartido: {"window_start": ..., "used": n}
SEARCH_BUDGET_KEY = "spotify_busquedas"
SEARCH_DAILY_LIMIT = 690              # Spotify corta a las ~700 por ventana de 24 h
SEARCH_RESERVE = 69                   # 10 % reservado a pistas recientes
# GET reservados: 130 para las escuchas (96 sincronizaciones al día + margen) y,
# desde el 09/12/2026, 150 para «Ahora suena» (now_playing.py, con su propio máximo)
GET_RESERVE = 280
SEARCH_WINDOW = timedelta(hours=24)
# Presupuesto de GET (/tracks/{id} + /artists/{id}): {"window_start": ..., "used": n}
GET_BUDGET_KEY = "spotify_gets"
GET_DAILY_LIMIT = 590                 # Spotify corta a los ~600 por ventana de 24 h
GET_PATHS = ("/tracks", "/artists", "/me/player/recently-played", "/me/player/currently-playing", "/playlists")   # comparten el presupuesto de GET
RECENT_DAYS = 14

# Tras un 401/403 (error de configuración) se bloquea Spotify este tiempo,
# para que el cron no repita el mismo error cada hora.
FATAL_BLOCK_HOURS = 6
MAX_ATTEMPTS = 5          # tras 5 errores seguidos, la tarea se deja en 'error'
BATCH = 50                # tareas que se leen de la cola de cada vez
# Parte mínima de cada ejecución de "completar por ID" reservada a artistas,
# mientras queden artistas con escuchas en los últimos 30 días sin completar
# (sus fotos son las que se ven en la web). Sin esto, el reparto proporcional
# a lo pendiente les daba ~2 % (unos 300 artistas frente a ~17.800 pistas).
ARTIST_RECENT_SHARE = 0.30
PROGRESS_EVERY = 50       # una línea de progreso cada 50 entidades
MAX_CONSECUTIVE_ERRORS = 10  # cortacircuitos: tantos errores seguidos = algo general va mal
ALBUM_TYPES = {"album", "single", "compilation"}
CORRECTIONS_FILE = REPO_ROOT / "ingest" / "correcciones.csv"


class TooManyErrors(Exception):
    """Muchos errores seguidos: se para la ejecución para no gastar cuota en balde."""


class BudgetExhausted(Exception):
    """No queda presupuesto (por ventana de 24 h o por ejecución)."""


class SearchBudgetExhausted(BudgetExhausted):
    """No quedan búsquedas."""


class GetBudgetExhausted(BudgetExhausted):
    """No quedan GET."""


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


def _fmt_int(n: int) -> str:
    return f"{n:,}".replace(",", ".")


class Progress:
    """Cuenta lo procesado en una fase y escribe una línea cada PROGRESS_EVERY.

    El tiempo estimado se calcula con el ritmo real de esta ejecución y lo que
    falta: el mínimo entre lo pendiente en la fase y lo que queda de
    presupuesto (``budget_left``, si se da).
    """

    def __init__(self, label: str, pending: int, client: SpotifyClient | None = None,
                 budget_left: Callable[[], int | None] | None = None):
        self.label = label
        self.pending = pending
        self.client = client
        self.budget_left = budget_left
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
        left = self.budget_left() if self.budget_left else None
        return remaining if left is None else min(remaining, left)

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


# Tarea "elegible": pendiente, o con error y ya le toca reintentar.
_ELIGIBLE = """(q.status = 'pending'
     or (q.status = 'error' and q.attempts < %(max_attempts)s
         and (q.next_attempt_at is null or q.next_attempt_at <= now())))"""


def _count_eligible(conn: psycopg.Connection, source: str, entity_type: str) -> int:
    return conn.execute(
        f"select count(*) from enrichment_task q where q.source = %(source)s and q.entity_type = %(type)s and {_ELIGIBLE}",
        {"source": source, "type": entity_type, "max_attempts": MAX_ATTEMPTS},
    ).fetchone()[0]


# ---------------------------------------------------------------------
# Límites de una ejecución
# ---------------------------------------------------------------------

@dataclass
class Limits:
    max_requests: int | None = None    # Spotify: peticiones totales en esta ejecución
    max_minutes: float | None = None
    max_searches: int | None = None    # Spotify: búsquedas en esta ejecución (además del presupuesto diario)
    max_gets: int | None = None        # Spotify: GET /tracks + /artists en esta ejecución

    def __post_init__(self):
        self._deadline = time.monotonic() + self.max_minutes * 60 if self.max_minutes else None

    def time_left(self) -> bool:
        return self._deadline is None or time.monotonic() < self._deadline


# ---------------------------------------------------------------------
# Presupuestos compartidos (búsquedas y GET)
# ---------------------------------------------------------------------

class QuotaBudget:
    """Contador por ventana de 24 h, guardado en ingest_state.

    Cada petición descuenta 1 de forma atómica (un solo UPDATE): aunque el
    cron y una tanda manual coincidieran, nunca se pasarían del límite.
    La ventana empieza con la primera petición y dura 24 h, como en Spotify.
    """

    def __init__(self, conn: psycopg.Connection, key: str, limit: int, reserve: int = 0,
                 per_run: int | None = None, exhausted_exc: type[BudgetExhausted] = BudgetExhausted,
                 label: str = "peticiones"):
        self.conn = conn
        self.key = key
        self.limit = limit
        self.reserve = reserve
        self.per_run = per_run
        self.exhausted_exc = exhausted_exc
        self.label = label
        self.used_this_run = 0
        conn.execute(
            """
            insert into ingest_state (key, value)
            values (%s, jsonb_build_object('window_start', now(), 'used', 0))
            on conflict (key) do nothing
            """,
            (key,),
        )

    def consume(self, reserved: bool = False) -> None:
        """Descuenta una petición o lanza la excepción de presupuesto agotado.
        ``reserved=True`` puede usar la reserva (solo pistas recientes)."""
        if self.per_run is not None and self.used_this_run >= self.per_run:
            raise self.exhausted_exc(f"límite de {self.per_run} {self.label} por ejecución")
        limit = self.limit if reserved else self.limit - self.reserve
        row = self.conn.execute(
            """
            update ingest_state
               set value = case
                     when (value->>'window_start')::timestamptz + %(window)s <= now()
                       then jsonb_build_object('window_start', now(), 'used', 1)
                     else jsonb_build_object('window_start', value->'window_start',
                                             'used', (value->>'used')::int + 1)
                   end,
                   updated_at = now()
             where key = %(key)s
               and ((value->>'window_start')::timestamptz + %(window)s <= now()
                    or (value->>'used')::int < %(limit)s)
            returning (value->>'used')::int
            """,
            {"key": self.key, "window": SEARCH_WINDOW, "limit": limit},
        ).fetchone()
        if row is None:
            raise self.exhausted_exc(f"{self.label}: presupuesto diario agotado")
        self.used_this_run += 1

    def exhaust_until(self, until: datetime) -> None:
        """Tras un 429: sincroniza con Spotify (agotado hasta ``until``)."""
        set_state(self.conn, self.key, {"window_start": (until - SEARCH_WINDOW).isoformat(), "used": self.limit})

    def left(self, reserved: bool = False) -> int:
        used, start = budget_status(self.conn, self.key)
        if start is None or start + SEARCH_WINDOW <= datetime.now(UTC):
            used = 0
        limit = self.limit if reserved else self.limit - self.reserve
        left = max(limit - used, 0)
        if self.per_run is not None:
            left = min(left, max(self.per_run - self.used_this_run, 0))
        return left


def SearchBudget(conn: psycopg.Connection, per_run: int | None = None) -> QuotaBudget:  # noqa: N802
    return QuotaBudget(conn, SEARCH_BUDGET_KEY, SEARCH_DAILY_LIMIT, SEARCH_RESERVE, per_run,
                       SearchBudgetExhausted, "búsquedas")


def GetBudget(conn: psycopg.Connection, per_run: int | None = None) -> QuotaBudget:  # noqa: N802
    return QuotaBudget(conn, GET_BUDGET_KEY, GET_DAILY_LIMIT, GET_RESERVE, per_run, GetBudgetExhausted, "GET")


def budget_status(conn: psycopg.Connection, key: str) -> tuple[int, datetime | None]:
    state = get_state(conn, key)
    if not state:
        return 0, None
    return int(state.get("used", 0)), datetime.fromisoformat(state["window_start"])


def search_budget_status(conn: psycopg.Connection) -> tuple[int, datetime | None]:
    return budget_status(conn, SEARCH_BUDGET_KEY)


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
# Correcciones manuales (ingest/correcciones.csv → name_correction)
# ---------------------------------------------------------------------

@dataclass(frozen=True)
class CorrectionsResult:
    loaded: int
    changed: int
    unresolved: list[str]


def load_corrections(conn: psycopg.Connection, path: Path | None = None) -> CorrectionsResult:
    """Carga el CSV de correcciones en name_correction (el CSV manda: lo que
    se quita del CSV se quita de la tabla). Las entidades cuya corrección es
    nueva o ha cambiado vuelven a 'pending' para procesarse otra vez.

    Columnas: tipo (pista | artista), artista, pista, spotify_id, omitir (sí/no), nota.
    Las líneas que empiezan por "#" son comentarios.
    """
    path = path or CORRECTIONS_FILE
    if not path.exists():
        return CorrectionsResult(0, 0, [])
    lines = [ln for ln in path.read_text(encoding="utf-8-sig").splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    rows = list(csv.DictReader(lines))

    wanted: dict[tuple[str, int], tuple[str | None, bool, str | None]] = {}
    unresolved = []
    for i, r in enumerate(rows, 1):
        tipo = (r.get("tipo") or "").strip().lower()
        artist_norm = norm_safe(r.get("artista"))
        spotify_id = (r.get("spotify_id") or "").strip() or None
        skip = (r.get("omitir") or "").strip().lower() in ("sí", "si", "s", "yes", "true", "1", "x")
        note = (r.get("nota") or "").strip() or None
        if not spotify_id and not skip:
            unresolved.append(f"fila {i}: falta spotify_id u omitir=sí")
            continue
        artist = conn.execute("select artist_key from dim_artist where name_norm = %s", (artist_norm,)).fetchone()
        if not artist:
            unresolved.append(f"fila {i}: artista '{r.get('artista')}' no existe")
            continue
        if tipo in ("artista", "artist"):
            wanted[("artist", artist[0])] = (spotify_id, skip, note)
        elif tipo in ("pista", "track"):
            track = conn.execute("select track_key from dim_track where artist_key = %s and name_norm = %s",
                                 (artist[0], norm_safe(r.get("pista")))).fetchone()
            if not track:
                unresolved.append(f"fila {i}: pista '{r.get('pista')}' de '{r.get('artista')}' no existe")
                continue
            wanted[("track", track[0])] = (spotify_id, skip, note)
        else:
            unresolved.append(f"fila {i}: tipo '{tipo}' no válido (pista | artista)")

    current = {(t, k): (sid, sk, n) for t, k, sid, sk, n in
               conn.execute("select entity_type, entity_key, spotify_id, skip, note from name_correction")}
    changed = [key for key, val in wanted.items() if current.get(key, (None, None, None))[:2] != val[:2]]
    removed = [key for key in current if key not in wanted]

    with conn.transaction():
        conn.execute("delete from name_correction")
        with conn.cursor() as cur:
            cur.executemany(
                "insert into name_correction (entity_type, entity_key, spotify_id, skip, note) values (%s, %s, %s, %s, %s)",
                [(t, k, sid, sk, n) for (t, k), (sid, sk, n) in wanted.items()],
            )
            cur.executemany(
                """
                update enrichment_task set status = 'pending', attempts = 0, last_error = null,
                       next_attempt_at = null, updated_at = now()
                 where entity_type = %s and entity_key = %s and source = 'spotify'
                """,
                changed + removed,
            )
    for msg in unresolved:
        log.warning("correcciones.csv: %s", msg)
    return CorrectionsResult(len(wanted), len(changed) + len(removed), unresolved)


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
        # Si antes había fallado, ya no: la web deja de avisar
        conn.execute("delete from ingest_state where key = 'spotify_auth_error'")
        return client
    # El refresh token caducó (6 meses desde que se autorizó) o se retiró el
    # acceso: la web (Playlists) avisa de que hay que volver a autorizar.
    conn.execute(
        """
        insert into ingest_state (key, value) values ('spotify_auth_error', jsonb_build_object('at', now()))
        on conflict (key) do update set value = excluded.value, updated_at = now()
        """)
    raise SpotifyAuthError(
        f"{last_error}. Vuelve a ejecutar 'python -m sona_ingest spotify-auth' y actualiza el secret."
    )


# ---------------------------------------------------------------------
# Spotify · selección de pistas por fase
# ---------------------------------------------------------------------

# Pistas elegibles con su nº de escuchas y su última escucha.
_TRACKS_BASE = f"""
    with plays as (
        select f.track_key, count(*) as n, max(f.played_at_utc) as last_played
          from enrichment_task q
          join fact_scrobble f on f.track_key = q.entity_key
         where q.entity_type = 'track' and q.source = 'spotify' and {_ELIGIBLE}
         group by f.track_key
    ),
    artist_plays as (select artist_key, count(*) as n from fact_scrobble group by 1),
    candidates as (
        select t.track_key, t.name as track_name, t.name_match as track_match,
               a.artist_key, a.name as artist_name, a.name_match as artist_match,
               a.spotify_artist_id, p.n, p.last_played, ap.n as artist_n,
               c.spotify_id as forced_id, coalesce(c.skip, false) as skip
          from plays p
          join dim_track  t on t.track_key = p.track_key
          join dim_artist a on a.artist_key = t.artist_key
          join artist_plays ap on ap.artist_key = a.artist_key
          left join name_correction c on c.entity_type = 'track' and c.entity_key = t.track_key
         -- Las pistas que ya tienen ID (p. ej. del historial) no se buscan:
         -- se completan con GET /tracks/{id} en su propia fase.
         where t.spotify_track_id is null
    )
"""

_TRACK_COLUMNS = "track_key, track_name, track_match, artist_key, artist_name, artist_match, forced_id, skip"

# Filtro y orden de cada fase.
_TRACK_PHASES = {
    # 1. Escuchadas en los últimos 14 días (usan la reserva del 10 %)
    "recent": f"""
        select {_TRACK_COLUMNS} from candidates
         where last_played >= now() - interval '{RECENT_DAYS} days'
         order by n desc, last_played desc
    """,
    # 2. Con 2 o más escuchas
    "multi": f"""
        select {_TRACK_COLUMNS} from candidates
         where n >= 2
         order by n desc, track_key
    """,
    # 3. Cola larga: UNA pista (la última escuchada) por cada artista sin ID
    #    de Spotify que aún no tenga ninguna pista procesada.
    "tail_first": f"""
        select {_TRACK_COLUMNS} from (
            select distinct on (c.artist_key) c.*
              from candidates c
             where c.n = 1 and c.spotify_artist_id is null
               and not exists (
                     select 1 from enrichment_task q2 join dim_track t2 on t2.track_key = q2.entity_key
                      where q2.entity_type = 'track' and q2.source = 'spotify'
                        and q2.status in ('done', 'not_found', 'skipped') and t2.artist_key = c.artist_key)
             order by c.artist_key, c.last_played desc
        ) x
         order by artist_n desc, artist_key
    """,
    # 5. Resto de la cola larga, lo más reciente primero
    "tail": f"""
        select {_TRACK_COLUMNS} from candidates
         where n = 1
         order by last_played desc, track_key
    """,
}

TRACK_PHASE_LABELS = {
    "recent": "Spotify · pistas recientes",
    "multi": "Spotify · pistas con 2+ escuchas",
    "tail_first": "Spotify · cola larga (1 pista por artista sin ID)",
    "tail": "Spotify · cola larga",
}


def _next_tracks(conn: psycopg.Connection, phase: str, limit: int) -> list[tuple]:
    return conn.execute(_TRACKS_BASE + _TRACK_PHASES[phase] + " limit %(limit)s",
                        {"max_attempts": MAX_ATTEMPTS, "limit": limit}).fetchall()


def _count_tracks(conn: psycopg.Connection, phase: str) -> int:
    return conn.execute(_TRACKS_BASE + f"select count(*) from ({_TRACK_PHASES[phase]}) x",
                        {"max_attempts": MAX_ATTEMPTS}).fetchone()[0]


# ---------------------------------------------------------------------
# Spotify · aplicar resultados
# ---------------------------------------------------------------------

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
               cover_url_md           = coalesce(%(cover_md)s, al.cover_url_md),
               cover_url_sm           = coalesce(%(cover_sm)s, al.cover_url_sm),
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
            "cover_md": album.cover_md,
            "cover_sm": album.cover_sm,
            "total": album.total_tracks,
            "name_match": norm_match(album.name),
            "track_key": track_key,
        },
    )


def _apply_track(conn: psycopg.Connection, track_key: int, artist_key: int, artist_match: str, sp: SpTrack,
                 id_source: str = "search") -> None:
    with conn.transaction():
        conn.execute(
            """
            update dim_track
               set spotify_track_id = %s, duration_ms = %s, explicit = %s, spotify_id_source = %s,
                   enrichment_status = 'done', updated_at = now()
             where track_key = %s
            """,
            (sp.id, sp.duration_ms, sp.explicit, id_source, track_key),
        )
        # El ID de Spotify del artista sale gratis de la pista, pero solo si
        # el nombre coincide entero: en un dúo encontrado por su primer
        # artista ("A + B" → "A") NO se le asigna el ID de "A" al dúo.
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


def _not_found(conn: psycopg.Connection, entity_type: str, key: int, note: str | None = None) -> None:
    table, key_col = ("dim_track", "track_key") if entity_type == "track" else ("dim_artist", "artist_key")
    with conn.transaction():
        mark_task(conn, entity_type, key, "spotify", "not_found", note)
        _set_status(conn, table, key_col, key, "not_found")


# ---------------------------------------------------------------------
# Spotify · fases de búsqueda de pistas
# ---------------------------------------------------------------------

@dataclass
class RunContext:
    """Lo que comparten las fases de una ejecución."""
    conn: psycopg.Connection
    client: SpotifyClient
    budget: QuotaBudget          # búsquedas
    limits: Limits
    counters: dict[str, int]
    gets: QuotaBudget | None = None   # GET /tracks + /artists

    def requests_left(self) -> bool:
        return self.limits.max_requests is None or self.client.requests_made < self.limits.max_requests

    def can_continue(self) -> bool:
        return self.limits.time_left() and self.requests_left()


def _search_track(ctx: RunContext, track_name: str, track_match: str, artist_name: str,
                  artist_match: str, album_matches: list[str], reserved: bool) -> SpTrack | None:
    """Busca la pista. Si no hay coincidencia y el artista es un dúo
    ("A + B", "A & B", "A i B"…), una segunda búsqueda con el primer artista."""
    ctx.budget.consume(reserved)
    sp = pick_track(ctx.client.search_tracks(norm_query(track_name), norm_query(artist_name)),
                    track_match, artist_match, album_matches)
    if sp is not None:
        return sp
    parts = split_collab(artist_name)
    if len(parts) < 2:
        return None
    first = parts[0]
    ctx.budget.consume(reserved)
    ctx.counters["duo_searches"] += 1
    return pick_track(ctx.client.search_tracks(norm_query(track_name), norm_query(first)),
                      track_match, norm_match(first), album_matches)


def _run_track_phase(ctx: RunContext, phase: str) -> None:
    reserved = phase == "recent"
    if not ctx.can_continue() or ctx.budget.left(reserved) == 0:
        return
    pending = _count_tracks(ctx.conn, phase)
    if not pending:
        return
    log.info("%s: %s en cola", TRACK_PHASE_LABELS[phase], _fmt_int(pending))
    progress = Progress(TRACK_PHASE_LABELS[phase], pending, ctx.client, lambda: ctx.budget.left(reserved))
    try:
        while ctx.can_continue():
            batch = _next_tracks(ctx.conn, phase, BATCH)
            if not batch:
                return
            for track_key, track_name, track_match, artist_key, artist_name, artist_match, forced_id, skip in batch:
                if not ctx.can_continue():
                    return
                if skip:
                    mark_task(ctx.conn, "track", track_key, "spotify", "skipped")
                    progress.record("skipped")
                    continue
                album_matches = [r[0] for r in ctx.conn.execute(
                    "select distinct al.name_match from fact_scrobble f join dim_album al on al.album_key = f.album_key "
                    "where f.track_key = %s", (track_key,))]
                try:
                    if forced_id:
                        sp = ctx.client.track(forced_id)  # GET /tracks/{id}: no gasta búsquedas
                    else:
                        sp = _search_track(ctx, track_name, track_match, artist_name, artist_match,
                                           album_matches, reserved)
                except SpotifyError as exc:
                    if exc.status == 404:
                        _not_found(ctx.conn, "track", track_key, "ID forzado inexistente")
                        ctx.counters["not_found"] += 1
                        progress.record("not_found")
                    else:
                        mark_task(ctx.conn, "track", track_key, "spotify", "error", str(exc))
                        ctx.counters["error"] += 1
                        progress.record("error")
                    continue

                if sp is None:
                    _not_found(ctx.conn, "track", track_key)
                    ctx.counters["not_found"] += 1
                    progress.record("not_found")
                else:
                    _apply_track(ctx.conn, track_key, artist_key, artist_match, sp,
                                 "manual" if forced_id else "search")
                    ctx.counters["done"] += 1
                    progress.record("done")
    finally:
        progress.finish()


# ---------------------------------------------------------------------
# Spotify · completar por ID (pistas y artistas que ya tienen ID)
# ---------------------------------------------------------------------

# Pistas con ID pendientes de completar. Para la búsqueda validada se usan
# los nombres del historial (los de Spotify), que encuentran mejor la pista.
_TRACKS_WITH_ID = f"""
    with plays as (select track_key, count(*) as n,
                          count(*) filter (where played_at_utc >= now() - interval '30 days') as recent
                     from fact_scrobble group by 1)
    select t.track_key, t.spotify_track_id, t.spotify_id_source, a.artist_key, a.name_match,
           coalesce(h.track_name, t.name), coalesce(h.artist_name, a.name)
      from enrichment_task q
      join dim_track t on t.track_key = q.entity_key
      join dim_artist a using (artist_key)
      left join plays p using (track_key)
      left join spotify_history_track h on h.spotify_track_uri = 'spotify:track:' || t.spotify_track_id
     where q.entity_type = 'track' and q.source = 'spotify' and {_ELIGIBLE}
       and t.spotify_track_id is not null
       and not (t.track_key = any(%(deferred)s::bigint[]))
     -- Primero lo escuchado en los últimos 30 días (lo que se ve en la web), luego el resto
     order by coalesce(p.recent, 0) desc, coalesce(p.n, 0) desc, t.track_key
"""

# Artistas con ID (llegado a través de sus pistas o de una corrección manual).
# Los artistas SIN ID no se buscan por nombre: esperan a que una pista lo traiga.
_ARTISTS_WITH_ID = f"""
    with artist_plays as (select artist_key, count(*) as n,
                                 count(*) filter (where played_at_utc >= now() - interval '30 days') as recent
                            from fact_scrobble group by 1)
    select a.artist_key, a.name, coalesce(c.spotify_id, a.spotify_artist_id), coalesce(c.skip, false),
           coalesce(ap.recent, 0) as recent
      from enrichment_task q
      join dim_artist a on a.artist_key = q.entity_key
      left join artist_plays ap on ap.artist_key = a.artist_key
      left join name_correction c on c.entity_type = 'artist' and c.entity_key = a.artist_key
     where q.entity_type = 'artist' and q.source = 'spotify' and {_ELIGIBLE}
       and (coalesce(c.spotify_id, a.spotify_artist_id) is not null or coalesce(c.skip, false))
       and not (a.artist_key = any(%(deferred)s::bigint[]))
     order by coalesce(ap.recent, 0) desc, coalesce(ap.n, 0) desc, a.artist_key
"""


def _count_with_id(conn: psycopg.Connection, sql: str) -> int:
    return conn.execute(f"select count(*) from ({sql}) x", {"max_attempts": MAX_ATTEMPTS, "deferred": []}).fetchone()[0]


def _count_recent_artists(conn: psycopg.Connection) -> int:
    """Artistas pendientes con escuchas en los últimos 30 días."""
    return conn.execute(f"select count(*) from ({_ARTISTS_WITH_ID}) x where x.recent > 0",
                        {"max_attempts": MAX_ATTEMPTS, "deferred": []}).fetchone()[0]


def track_share(pending_t: int, pending_a: int, recent_a: int) -> float:
    """Fracción de la ejecución para pistas: proporcional a lo pendiente, pero
    dejando al menos ARTIST_RECENT_SHARE a los artistas mientras haya
    artistas recientes por completar."""
    if pending_t + pending_a == 0:
        return 0.0
    share = pending_t / (pending_t + pending_a)
    if recent_a > 0 and pending_t > 0:
        share = min(share, 1 - ARTIST_RECENT_SHARE)
    return share


class _Deferred(Exception):
    """El elemento no se pudo completar en esta ejecución (sin presupuesto)."""


def _try_search(ctx: RunContext, state: dict) -> bool:
    """¿Se puede gastar una búsqueda ahora? Consume una si es así."""
    if not state["search"]:
        return False
    try:
        ctx.budget.consume()
        return True
    except BudgetExhausted:
        state["search"] = False
        return False


def _try_get(ctx: RunContext, state: dict) -> bool:
    if not state["get"] or ctx.gets is None:
        return False
    try:
        ctx.gets.consume()
        return True
    except BudgetExhausted:
        state["get"] = False
        return False


def _call(ctx: RunContext, state: dict, kind: str, fn):
    """Llama a Spotify; un 429 agota SOLO el presupuesto de ese tipo."""
    try:
        return fn()
    except SpotifyBlocked as exc:
        if not _handle_blocked(ctx, exc):
            raise
        state[kind] = False
        return None


def _complete_track(ctx: RunContext, state: dict, row: tuple) -> str:
    from dataclasses import replace

    track_key, spotify_id, id_source, artist_key, artist_match, sp_track_name, sp_artist_name = row
    sp = None
    if _try_search(ctx, state):
        results = _call(ctx, state, "search",
                        lambda: ctx.client.search_tracks(norm_query(sp_track_name), norm_query(sp_artist_name)))
        sp = next((r for r in results or [] if r.id == spotify_id), None)
        if sp is not None:
            ctx.counters["search_hits"] += 1
    if sp is None:
        if not _try_get(ctx, state):
            raise _Deferred()
        try:
            sp = _call(ctx, state, "get", lambda: ctx.client.track(spotify_id))
        except SpotifyError as exc:
            if exc.status == 404:   # retirada del catálogo: se conserva el ID
                _not_found(ctx.conn, "track", track_key, "GET /tracks: 404")
                return "not_found"
            raise
        if sp is None:
            raise _Deferred()
        ctx.counters["track_gets"] += 1
    # Se conserva el ID del historial aunque Spotify devuelva otro (relinking de mercado)
    _apply_track(ctx.conn, track_key, artist_key, artist_match, replace(sp, id=spotify_id), id_source or "history")
    return "done"


def _complete_artist(ctx: RunContext, state: dict, row: tuple) -> str:
    artist_key, name, spotify_id, skip, _recent = row
    if skip:
        mark_task(ctx.conn, "artist", artist_key, "spotify", "skipped")
        return "skipped"
    sp = None
    if _try_search(ctx, state):
        results = _call(ctx, state, "search", lambda: ctx.client.search_artists(norm_query(name)))
        sp = next((r for r in results or [] if r.id == spotify_id), None)   # validada por ID, nunca por nombre
        if sp is not None:
            ctx.counters["search_hits"] += 1
    if sp is None:
        if not _try_get(ctx, state):
            raise _Deferred()
        try:
            sp = _call(ctx, state, "get", lambda: ctx.client.artist(spotify_id))
        except SpotifyError as exc:
            if exc.status == 404:
                _not_found(ctx.conn, "artist", artist_key, "GET /artists: 404")
                return "not_found"
            raise
        if sp is None:
            raise _Deferred()
        ctx.counters["artist_gets"] += 1
    _apply_artist(ctx.conn, artist_key, sp)
    return "done"


def _run_id_completion(ctx: RunContext) -> None:
    """Completa pistas y artistas con ID, repartiendo la ejecución entre ambos
    en proporción a lo pendiente (con un mínimo para artistas recientes, ver
    track_share) y, dentro de cada uno, por escuchas."""
    state = {"search": ctx.budget.left() > 0, "get": ctx.gets is not None and ctx.gets.left() > 0}
    if not ctx.can_continue() or not (state["search"] or state["get"]):
        return
    pending_t = _count_with_id(ctx.conn, _TRACKS_WITH_ID)
    pending_a = _count_with_id(ctx.conn, _ARTISTS_WITH_ID)
    if not pending_t and not pending_a:
        return
    recent_a = _count_recent_artists(ctx.conn)
    share_t = track_share(pending_t, pending_a, recent_a)
    log.info("Spotify · completar por ID: %s pistas y %s artistas en cola (%s con escuchas recientes; "
             "reparto %.0f %% / %.0f %%) · búsquedas disponibles %d · GET disponibles %d",
             _fmt_int(pending_t), _fmt_int(pending_a), _fmt_int(recent_a), 100 * share_t, 100 * (1 - share_t),
             ctx.budget.left(), ctx.gets.left() if ctx.gets else 0)

    def budget_left() -> int:
        return ctx.budget.left() + (ctx.gets.left() if ctx.gets else 0)

    prog = {"track": Progress("Spotify · pistas por ID", pending_t, ctx.client, budget_left),
            "artist": Progress("Spotify · artistas por ID", pending_a, ctx.client, budget_left)}
    deferred = {"track": [], "artist": []}
    queue = {"track": [], "artist": []}
    exhausted = {"track": pending_t == 0, "artist": pending_a == 0}
    sql = {"track": _TRACKS_WITH_ID, "artist": _ARTISTS_WITH_ID}
    done = {"track": 0, "artist": 0}
    since_recount = 0
    try:
        while ctx.can_continue() and (state["search"] or state["get"]):
            # Cada BATCH elementos se recuenta lo pendiente: completar pistas da
            # ID a sus artistas, que entran en la cola durante la misma ejecución.
            if since_recount >= BATCH:
                since_recount = 0
                pending_t = _count_with_id(ctx.conn, _TRACKS_WITH_ID)
                pending_a = _count_with_id(ctx.conn, _ARTISTS_WITH_ID)
                if pending_t + pending_a == 0:
                    return
                share_t = track_share(pending_t, pending_a, _count_recent_artists(ctx.conn))
                done = {"track": 0, "artist": 0}
                for kind, n in (("track", pending_t), ("artist", pending_a)):
                    if n > 0 and exhausted[kind]:
                        exhausted[kind] = False
                        queue[kind] = []
            for kind in ("track", "artist"):
                if not queue[kind] and not exhausted[kind]:
                    queue[kind] = ctx.conn.execute(sql[kind] + " limit %(limit)s",
                                                   {"max_attempts": MAX_ATTEMPTS, "deferred": deferred[kind],
                                                    "limit": BATCH}).fetchall()
                    exhausted[kind] = not queue[kind]
            if exhausted["track"] and exhausted["artist"]:
                return
            # Reparto según track_share
            total = done["track"] + done["artist"]
            kind = "track" if (not exhausted["track"] and (exhausted["artist"] or done["track"] <= share_t * total)) \
                else "artist"
            row = queue[kind].pop(0)
            since_recount += 1
            try:
                outcome = (_complete_track if kind == "track" else _complete_artist)(ctx, state, row)
            except _Deferred:
                deferred[kind].append(row[0])
                continue
            except SpotifyError as exc:
                mark_task(ctx.conn, kind, row[0], "spotify", "error", str(exc))
                ctx.counters["error"] += 1
                prog[kind].record("error")
                continue
            done[kind] += 1
            ctx.counters["done" if outcome == "done" else "not_found" if outcome == "not_found" else "skipped"] += 1
            prog[kind].record(outcome)
    finally:
        for p in prog.values():
            p.finish()


# ---------------------------------------------------------------------
# Spotify · artistas (aplicar resultado)
# ---------------------------------------------------------------------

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
               set spotify_artist_id = %s, image_url = %s, image_url_md = %s, image_url_sm = %s,
                   enrichment_status = 'done', updated_at = now()
             where artist_key = %s
            """,
            (sp.id, sp.image_url, sp.image_md, sp.image_sm, artist_key),
        )
        _upsert_genres(conn, artist_key, sp.genres, "spotify")
        mark_task(conn, "artist", artist_key, "spotify", "done")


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


def _handle_blocked(ctx: RunContext, exc: SpotifyBlocked) -> bool:
    """Registra el 429. Devuelve True si solo afecta a las búsquedas (y se
    puede seguir con los GET de artistas)."""
    _record_quota(ctx.conn, ctx.client, exc)
    if exc.path == "/search":
        ctx.budget.exhaust_until(exc.until)
        log.warning("Búsquedas agotadas hasta %s (Spotify pide %d s). Sigo con los GET.",
                    exc.until.astimezone().strftime("%d/%m %H:%M"), exc.retry_after_s)
        return True
    if ctx.gets is not None and exc.path.startswith(GET_PATHS):
        ctx.gets.exhaust_until(exc.until)
        log.warning("GET agotados hasta %s (Spotify pide %d s). Sigo con las búsquedas.",
                    exc.until.astimezone().strftime("%d/%m %H:%M"), exc.retry_after_s)
        return True
    set_state(ctx.conn, SPOTIFY_BLOCK_KEY, {"until": exc.until.isoformat(), "retry_after_s": exc.retry_after_s,
                                            "path": exc.path, "reason": exc.reason})
    log.warning("Spotify pide esperar %d s en %s: bloqueado hasta %s. Lo pendiente queda para después.",
                exc.retry_after_s, exc.path, exc.until.astimezone().strftime("%d/%m %H:%M"))
    return False


def run_spotify(conn: psycopg.Connection, client_factory, limits: Limits) -> dict[str, int]:
    """Una ejecución de enriquecimiento con Spotify, dentro de los límites."""
    counters = {"done": 0, "not_found": 0, "error": 0, "skipped": 0, "requests": 0, "searches": 0, "recent_new": 0,
                "duo_searches": 0, "search_hits": 0, "track_gets": 0, "artist_gets": 0, "gets": 0}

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
    corrections = load_corrections(conn)
    if corrections.changed:
        log.info("Correcciones: %d cargadas, %d entidades vuelven a la cola.", corrections.loaded, corrections.changed)

    budget = SearchBudget(conn, per_run=limits.max_searches)
    gets = GetBudget(conn, per_run=limits.max_gets)
    used, start = search_budget_status(conn)
    window = (f"ventana desde {start.astimezone().strftime('%d/%m %H:%M')}"
              if start and start + SEARCH_WINDOW > datetime.now(UTC) else "ventana nueva")
    log.info("Spotify · en cola: %s pistas y %s artistas · búsquedas: quedan %d (+%d reservadas a novedades), %s"
             " · GET: quedan %d%s",
             _fmt_int(_count_eligible(conn, "spotify", "track")),
             _fmt_int(_count_eligible(conn, "spotify", "artist")),
             budget.left(), SEARCH_RESERVE if budget.left(True) > budget.left() else 0, window, gets.left(),
             f" · máx. {limits.max_requests} peticiones" if limits.max_requests is not None else "")

    client: SpotifyClient = client_factory()
    ctx = RunContext(conn, client, budget, limits, counters, gets)
    try:
        # 0. Captura de recently-played (1 GET): da ID a las pistas nuevas sin búsqueda.
        _run_recent(ctx)
        # 1-4. Pistas SIN ID: búsqueda por nombre.
        searching = True
        for step in ("recent", "multi", "tail_first", "tail"):
            if not searching:
                break
            try:
                _run_track_phase(ctx, step)
            except SearchBudgetExhausted as exc:
                if step == "recent":
                    continue  # la reserva se agotó, pero el resto del presupuesto sigue
                log.info("Búsquedas: %s.", exc)
                searching = False
            except SpotifyBlocked as exc:
                if not _handle_blocked(ctx, exc):
                    return counters
                searching = False
        # 5. Completar por ID pistas y artistas (búsqueda validada por ID → GET).
        _run_id_completion(ctx)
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
        counters["searches"] = budget.used_this_run
        counters["gets"] = gets.used_this_run
    return counters


def _run_recent(ctx: RunContext) -> None:
    """Captura de recently-played (ver recent.py). Un fallo aquí NO para el
    resto del enriquecimiento: se registra y se sigue."""
    # Usa la reserva de GET: completar pistas no puede dejarla sin presupuesto
    if ctx.gets is None or ctx.gets.left(reserved=True) <= 0:
        log.info("Spotify · recently-played: sin GET disponibles; se captura en la próxima ejecución.")
        return
    try:
        new, fresh = recent.capture(ctx.conn, ctx.client, lambda: ctx.gets.consume(reserved=True))
        cal = recent.calibrate(ctx.conn)
        matched = recent.match(ctx.conn, cal["mode"])
        assigned = recent.assign(
            ctx.conn, fresh,
            lambda tk, ak, am, sp: _apply_track(ctx.conn, tk, ak, am, sp, "recently_played"),
        )
        playlists = recent.resolve_playlists(ctx.conn, ctx.client, lambda: ctx.gets.consume(reserved=True))
        if playlists:
            log.info("Spotify · playlists de «Llegó por»: %s", dict(playlists))
    except BudgetExhausted:
        return
    except SpotifyBlocked as exc:
        _handle_blocked(ctx, exc)   # agota los GET (o bloquea si fuera otra cosa)
        return
    except (SpotifyError, SpotifyFatalError) as exc:
        log.error("Spotify · recently-played falló (%s). Sigo con el resto del enriquecimiento.", exc)
        return
    ctx.counters["recent_new"] = new
    log.info("Spotify · recently-played: played_at = %s de la escucha (%s, %d muestras) · emparejadas %s · %s",
             "final" if cal["mode"] == "end" else "inicio", "calibrado" if cal["fiable"] else "provisional",
             cal["n"], dict(matched) or "ninguna nueva", dict(assigned) or "ninguna pista nueva con ID")


def run_recent_only(conn: psycopg.Connection, client_factory) -> None:
    """Solo la captura de recently-played (comando recent-played, a mano)."""
    if get_state(conn, SPOTIFY_PAUSE_KEY) or spotify_blocked_until(conn):
        log.warning("Spotify está en pausa o bloqueado: no se le llama.")
        return
    counters: dict[str, int] = {}
    ctx = RunContext(conn, client_factory(), SearchBudget(conn), Limits(), counters, GetBudget(conn))
    _run_recent(ctx)


def _record_quota(conn: psycopg.Connection, client: SpotifyClient, exc: SpotifyBlocked) -> None:
    """Apunta cuántas peticiones/búsquedas llevaba esta ejecución al 429."""
    state = get_state(conn, SPOTIFY_QUOTA_KEY) or {"observaciones": []}
    obs = {
        "at": datetime.now(UTC).isoformat(),
        "path": exc.path,
        "reason": exc.reason,
        "retry_after_s": exc.retry_after_s,
        "busquedas_hasta_429": getattr(client, "search_requests", None),
        "peticiones_hasta_429": client.requests_made,
        "peticiones_por_endpoint": dict(getattr(client, "requests_by_path", {}) or {}),
        "primera_busqueda_at": client.first_search_at.isoformat() if getattr(client, "first_search_at", None) else None,
    }
    state["observaciones"] = (state["observaciones"] + [obs])[-20:]
    set_state(conn, SPOTIFY_QUOTA_KEY, state)
    log.warning("Cuota: %s búsquedas (%d peticiones en total) hasta el 429 en %s · Retry-After %d s · %s",
                obs["busquedas_hasta_429"], client.requests_made, exc.path, exc.retry_after_s, exc.reason or "-")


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


def run_lastfm_stats(conn: psycopg.Connection, client: LastfmClient, limits: Limits) -> int:
    """Escuchas globales (y oyentes) de los artistas ya enriquecidos que aún
    no las tienen: los anteriores al 25/10/2026, que solo guardaban oyentes.
    Una llamada por artista y una sola vez (queda guardado)."""
    rows = conn.execute(
        """
        select a.artist_key, a.name
          from dim_artist a
          join enrichment_task q on q.entity_type = 'artist' and q.source = 'lastfm' and q.entity_key = a.artist_key
         where q.status = 'done' and a.lastfm_stats_at is null
         order by a.artist_key
        """
    ).fetchall()
    if not rows:
        return 0
    log.info("Last.fm · escuchas globales pendientes: %s artistas", _fmt_int(len(rows)))
    done = 0
    for artist_key, name in rows:
        if not limits.time_left():
            break
        try:
            listeners, playcount = client.artist_stats(name)
        except LastfmError as exc:
            # Sin dato (artista renombrado o borrado en Last.fm): se marca para no repetir
            log.debug("artist.getInfo %s: %s", name, exc)
            listeners, playcount = None, None
        conn.execute(
            "update dim_artist set lastfm_listeners = coalesce(%s, lastfm_listeners), lastfm_playcount = %s, "
            "lastfm_stats_at = now(), updated_at = now() where artist_key = %s",
            (listeners, playcount, artist_key),
        )
        done += 1
        if done % 500 == 0:
            log.info("Last.fm · escuchas globales: %s de %s", _fmt_int(done), _fmt_int(len(rows)))
    log.info("Last.fm · escuchas globales: %s artistas actualizados.", _fmt_int(done))
    return done


def run_lastfm(conn: psycopg.Connection, client: LastfmClient, limits: Limits) -> dict[str, int]:
    counters = {"done": 0, "not_found": 0, "error": 0}
    sync_tasks(conn)
    pending = _count_eligible(conn, "lastfm", "artist")
    log.info("Last.fm · en cola: %s artistas pendientes (2 llamadas por artista)%s",
             _fmt_int(pending), f" · máx. {limits.max_minutes:g} min" if limits.max_minutes else "")
    if not pending:
        # Con la cola al día, el tiempo que sobra completa las escuchas globales
        run_lastfm_stats(conn, client, limits)
        return counters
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
            relations = rebuild_genres(conn, load_exclusions(), load_synonyms())
            rebuild_macros(conn)
            log.info("Géneros de Last.fm y macrogéneros recalculados: %d relaciones artista–género.", relations)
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
                listeners, playcount = client.artist_stats(name)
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
                conn.execute("update dim_artist set lastfm_listeners = %s, lastfm_playcount = %s, "
                             "lastfm_stats_at = now(), updated_at = now() where artist_key = %s",
                             (listeners, playcount, artist_key))
                mark_task(conn, "artist", artist_key, "lastfm", "done")
            counters["done"] += 1
            progress.record("done")


# ---------------------------------------------------------------------
# Mantenimiento
# ---------------------------------------------------------------------

def renormalize_names(conn: psycopg.Connection) -> int:
    """Recalcula name_match en las dimensiones tras cambiar las reglas de
    normalización (p. ej. al añadir "unplugged"). name_norm no cambia."""
    changed = 0
    for table, key in (("dim_artist", "artist_key"), ("dim_album", "album_key"), ("dim_track", "track_key")):
        rows = conn.execute(f"select {key}, name, name_match from {table}").fetchall()
        updates = [(norm_match(name), k) for k, name, current in rows if norm_match(name) != current]
        if updates:
            with conn.transaction(), conn.cursor() as cur:
                cur.executemany(f"update {table} set name_match = %s, updated_at = now() where {key} = %s", updates)
        changed += len(updates)
    return changed


def queue_summary(conn: psycopg.Connection) -> list[tuple]:
    return conn.execute(
        """
        select source, entity_type, status, count(*)
          from enrichment_task group by 1, 2, 3 order by 1, 2, 3
        """
    ).fetchall()
