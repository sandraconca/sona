"""Enriquecimiento progresivo: Spotify (IDs, imágenes, portadas, duración,
géneros) y Last.fm (tags y oyentes globales).

Ideas clave:
* **Cola** (``enrichment_task``): una tarea por entidad y fuente. Lo que
  está ``done`` nunca se vuelve a pedir: es la caché.
* **Presupuesto de búsquedas** compartido (cron + tandas manuales): Spotify
  admite ~700 búsquedas por ventana de 24 h, contada desde la primera. Usamos
  690 y reservamos el 10 % para pistas escuchadas en los últimos 14 días.
  ``GET /artists/{id}`` tiene cuota aparte y no gasta de este presupuesto.
* **Orden** de gasto en cada ejecución:
    1. pistas recientes (últimos 14 días)            → reserva del 10 %
    2. pistas con 2+ escuchas, por escuchas
    3. cola larga: UNA pista por cada artista sin ID de Spotify
    4. artistas sin ID, buscados por nombre
    5. resto de la cola larga
    6. artistas con ID → GET /artists/{id} (imagen y géneros; sin búsqueda)
* **Límites** por ejecución: --max-searches, --max-requests y --max-minutes.
* **Bloqueos**: un 429 en /search agota el presupuesto hasta la hora que diga
  Spotify (los GET de artistas siguen). Un 429 en otro endpoint, o un
  401/403, bloquea Spotify entero (``spotify_bloqueado_hasta``).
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
    pick_artist,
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
SEARCH_WINDOW = timedelta(hours=24)
RECENT_DAYS = 14

# Tras un 401/403 (error de configuración) se bloquea Spotify este tiempo,
# para que el cron no repita el mismo error cada hora.
FATAL_BLOCK_HOURS = 6
MAX_ATTEMPTS = 5          # tras 5 errores seguidos, la tarea se deja en 'error'
BATCH = 50                # tareas que se leen de la cola de cada vez
PROGRESS_EVERY = 50       # una línea de progreso cada 50 entidades
MAX_CONSECUTIVE_ERRORS = 10  # cortacircuitos: tantos errores seguidos = algo general va mal
ALBUM_TYPES = {"album", "single", "compilation"}
CORRECTIONS_FILE = REPO_ROOT / "ingest" / "correcciones.csv"


class TooManyErrors(Exception):
    """Muchos errores seguidos: se para la ejecución para no gastar cuota en balde."""


class SearchBudgetExhausted(Exception):
    """No quedan búsquedas (por ventana de 24 h o por ejecución)."""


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
    max_track_gets: int | None = None  # Spotify: GET /tracks/{id} en esta ejecución

    def __post_init__(self):
        self._deadline = time.monotonic() + self.max_minutes * 60 if self.max_minutes else None

    def time_left(self) -> bool:
        return self._deadline is None or time.monotonic() < self._deadline


# ---------------------------------------------------------------------
# Presupuesto de búsquedas compartido
# ---------------------------------------------------------------------

class SearchBudget:
    """Contador de búsquedas por ventana de 24 h, guardado en ingest_state.

    Cada búsqueda descuenta 1 de forma atómica (un solo UPDATE): aunque el
    cron y una tanda manual coincidieran, nunca se pasarían del límite.
    La ventana empieza con la primera búsqueda y dura 24 h, como en Spotify.
    """

    def __init__(self, conn: psycopg.Connection, per_run: int | None = None):
        self.conn = conn
        self.per_run = per_run
        self.used_this_run = 0
        conn.execute(
            """
            insert into ingest_state (key, value)
            values (%s, jsonb_build_object('window_start', now(), 'used', 0))
            on conflict (key) do nothing
            """,
            (SEARCH_BUDGET_KEY,),
        )

    def consume(self, reserved: bool = False) -> None:
        """Descuenta una búsqueda o lanza SearchBudgetExhausted.
        ``reserved=True`` solo para pistas recientes: pueden usar la reserva."""
        if self.per_run is not None and self.used_this_run >= self.per_run:
            raise SearchBudgetExhausted(f"límite de {self.per_run} búsquedas por ejecución")
        limit = SEARCH_DAILY_LIMIT if reserved else SEARCH_DAILY_LIMIT - SEARCH_RESERVE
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
            {"key": SEARCH_BUDGET_KEY, "window": SEARCH_WINDOW, "limit": limit},
        ).fetchone()
        if row is None:
            raise SearchBudgetExhausted(
                "presupuesto diario agotado" if reserved else "presupuesto diario agotado (queda la reserva para novedades)"
            )
        self.used_this_run += 1

    def exhaust_until(self, until: datetime) -> None:
        """Tras un 429 en /search: sincroniza con Spotify (agotado hasta ``until``)."""
        set_state(self.conn, SEARCH_BUDGET_KEY,
                  {"window_start": (until - SEARCH_WINDOW).isoformat(), "used": SEARCH_DAILY_LIMIT})

    def left(self, reserved: bool = False) -> int:
        used, start = search_budget_status(self.conn)
        if start is None or start + SEARCH_WINDOW <= datetime.now(UTC):
            used = 0
        limit = SEARCH_DAILY_LIMIT if reserved else SEARCH_DAILY_LIMIT - SEARCH_RESERVE
        left = max(limit - used, 0)
        if self.per_run is not None:
            left = min(left, max(self.per_run - self.used_this_run, 0))
        return left


def search_budget_status(conn: psycopg.Connection) -> tuple[int, datetime | None]:
    state = get_state(conn, SEARCH_BUDGET_KEY)
    if not state:
        return 0, None
    return int(state.get("used", 0)), datetime.fromisoformat(state["window_start"])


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
        return client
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
    budget: SearchBudget
    limits: Limits
    counters: dict[str, int]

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
# Spotify · pistas que ya tienen ID (historial) → GET /tracks/{id}
# ---------------------------------------------------------------------

_TRACKS_BY_ID = f"""
    with plays as (select track_key, count(*) as n from fact_scrobble group by 1)
    select t.track_key, t.spotify_track_id, t.spotify_id_source, a.artist_key, a.name_match
      from enrichment_task q
      join dim_track t on t.track_key = q.entity_key
      join dim_artist a using (artist_key)
      left join plays p using (track_key)
     where q.entity_type = 'track' and q.source = 'spotify' and {_ELIGIBLE}
       and t.spotify_track_id is not null
     order by coalesce(p.n, 0) desc, t.track_key
"""


def _run_tracks_by_id(ctx: RunContext) -> None:
    """Completa (duración, explicit, álbum, ID del artista) las pistas cuyo
    ID ya conocemos. No gasta búsquedas. Se conserva el ID del historial
    aunque Spotify devuelva otro por el "relinking" de mercado."""
    from dataclasses import replace

    cap = ctx.limits.max_track_gets
    start = ctx.client.requests_made

    def can_continue() -> bool:
        return ctx.can_continue() and (cap is None or ctx.client.requests_made - start < cap)

    if not can_continue():
        return
    params = {"max_attempts": MAX_ATTEMPTS}
    pending = ctx.conn.execute(f"select count(*) from ({_TRACKS_BY_ID}) x", params).fetchone()[0]
    if not pending:
        return
    label = "Spotify · pistas con ID (GET /tracks)"
    log.info("%s: %s en cola", label, _fmt_int(pending))
    progress = Progress(label, pending, ctx.client,
                        (lambda: max(cap - (ctx.client.requests_made - start), 0)) if cap is not None else None)
    try:
        while can_continue():
            batch = ctx.conn.execute(_TRACKS_BY_ID + " limit %(limit)s", {**params, "limit": BATCH}).fetchall()
            if not batch:
                return
            for track_key, spotify_id, id_source, artist_key, artist_match in batch:
                if not can_continue():
                    return
                try:
                    sp = ctx.client.track(spotify_id)
                except SpotifyError as exc:
                    if exc.status == 404:   # retirada del catálogo: se conserva el ID
                        _not_found(ctx.conn, "track", track_key, "GET /tracks: 404")
                        ctx.counters["not_found"] += 1
                        progress.record("not_found")
                    else:
                        mark_task(ctx.conn, "track", track_key, "spotify", "error", str(exc))
                        ctx.counters["error"] += 1
                        progress.record("error")
                    continue
                _apply_track(ctx.conn, track_key, artist_key, artist_match, replace(sp, id=spotify_id),
                             id_source or "history")
                ctx.counters["done"] += 1
                ctx.counters["track_gets"] += 1
                progress.record("done")
    finally:
        progress.finish()


# ---------------------------------------------------------------------
# Spotify · artistas
# ---------------------------------------------------------------------

_ARTISTS_BASE = f"""
    with track_plays as (select track_key, count(*) as n from fact_scrobble group by 1),
    artist_plays as (select artist_key, count(*) as n from fact_scrobble group by 1),
    eligible_tracks as (
        select t.artist_key, tp.n
          from enrichment_task q
          join dim_track t on t.track_key = q.entity_key
          join track_plays tp on tp.track_key = t.track_key
         where q.entity_type = 'track' and q.source = 'spotify' and {_ELIGIBLE}
    ),
    processed as (
        select distinct t.artist_key
          from enrichment_task q join dim_track t on t.track_key = q.entity_key
         where q.entity_type = 'track' and q.source = 'spotify' and q.status in ('done', 'not_found', 'skipped')
    ),
    candidates as (
        select a.artist_key, a.name, a.name_match,
               coalesce(c.spotify_id, a.spotify_artist_id) as spotify_id,
               coalesce(c.skip, false) as skip, ap.n,
               -- Un artista sin ID "espera" a que su ID llegue a través de una
               -- pista (más fiable que buscarlo por nombre) mientras tenga
               -- pistas con 2+ escuchas pendientes, o mientras no se haya
               -- intentado aún ninguna de sus pistas.
               (exists (select 1 from eligible_tracks e where e.artist_key = a.artist_key and e.n >= 2)
                or (a.artist_key not in (select artist_key from processed)
                    and exists (select 1 from eligible_tracks e where e.artist_key = a.artist_key))) as waiting
          from enrichment_task q
          join dim_artist a on a.artist_key = q.entity_key
          join artist_plays ap on ap.artist_key = a.artist_key
          left join name_correction c on c.entity_type = 'artist' and c.entity_key = a.artist_key
         where q.entity_type = 'artist' and q.source = 'spotify' and {_ELIGIBLE}
    )
"""

_ARTIST_PHASES = {
    # 4. Sin ID: búsqueda por nombre (gasta búsquedas)
    "search": "select artist_key, name, name_match, spotify_id, skip from candidates "
              "where spotify_id is null and not waiting order by n desc, artist_key",
    # 6. Con ID: GET /artists/{id} (no gasta búsquedas)
    "by_id": "select artist_key, name, name_match, spotify_id, skip from candidates "
             "where spotify_id is not null or skip order by n desc, artist_key",
}

ARTIST_PHASE_LABELS = {
    "search": "Spotify · artistas sin ID (búsqueda por nombre)",
    "by_id": "Spotify · artistas con ID (imagen y géneros)",
}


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


def _run_artist_phase(ctx: RunContext, phase: str) -> None:
    uses_search = phase == "search"
    if not ctx.can_continue() or (uses_search and ctx.budget.left() == 0):
        return
    sql = _ARTISTS_BASE + _ARTIST_PHASES[phase]
    params = {"max_attempts": MAX_ATTEMPTS}
    pending = ctx.conn.execute(f"{_ARTISTS_BASE} select count(*) from ({_ARTIST_PHASES[phase]}) x", params).fetchone()[0]
    if not pending:
        return
    log.info("%s: %s en cola", ARTIST_PHASE_LABELS[phase], _fmt_int(pending))
    progress = Progress(ARTIST_PHASE_LABELS[phase], pending, ctx.client,
                        (lambda: ctx.budget.left()) if uses_search else None)
    try:
        while ctx.can_continue():
            batch = ctx.conn.execute(sql + " limit %(limit)s", {**params, "limit": BATCH}).fetchall()
            if not batch:
                return
            for artist_key, name, artist_match, spotify_id, skip in batch:
                if not ctx.can_continue():
                    return
                if skip:
                    mark_task(ctx.conn, "artist", artist_key, "spotify", "skipped")
                    progress.record("skipped")
                    continue
                try:
                    if spotify_id:
                        sp = ctx.client.artist(spotify_id)
                    else:
                        ctx.budget.consume()
                        sp = pick_artist(ctx.client.search_artists(norm_query(name)), artist_match)
                except SpotifyError as exc:
                    if exc.status == 404:
                        sp = None
                    else:
                        mark_task(ctx.conn, "artist", artist_key, "spotify", "error", str(exc))
                        ctx.counters["error"] += 1
                        progress.record("error")
                        continue
                if sp is None:
                    _not_found(ctx.conn, "artist", artist_key)
                    ctx.counters["not_found"] += 1
                    progress.record("not_found")
                else:
                    _apply_artist(ctx.conn, artist_key, sp)
                    ctx.counters["done"] += 1
                    progress.record("done")
    finally:
        progress.finish()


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
        log.warning("Búsquedas agotadas hasta %s (Spotify pide %d s). Sigo con lo que no busca.",
                    exc.until.astimezone().strftime("%d/%m %H:%M"), exc.retry_after_s)
        return True
    set_state(ctx.conn, SPOTIFY_BLOCK_KEY, {"until": exc.until.isoformat(), "retry_after_s": exc.retry_after_s,
                                            "path": exc.path, "reason": exc.reason})
    log.warning("Spotify pide esperar %d s en %s: bloqueado hasta %s. Lo pendiente queda para después.",
                exc.retry_after_s, exc.path, exc.until.astimezone().strftime("%d/%m %H:%M"))
    return False


def run_spotify(conn: psycopg.Connection, client_factory, limits: Limits) -> dict[str, int]:
    """Una ejecución de enriquecimiento con Spotify, dentro de los límites."""
    counters = {"done": 0, "not_found": 0, "error": 0, "requests": 0, "searches": 0, "duo_searches": 0,
                "track_gets": 0}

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
    used, start = search_budget_status(conn)
    window = (f"ventana desde {start.astimezone().strftime('%d/%m %H:%M')}"
              if start and start + SEARCH_WINDOW > datetime.now(UTC) else "ventana nueva")
    log.info("Spotify · en cola: %s pistas y %s artistas · búsquedas: quedan %d (+%d reservadas a novedades) · %s%s",
             _fmt_int(_count_eligible(conn, "spotify", "track")),
             _fmt_int(_count_eligible(conn, "spotify", "artist")),
             budget.left(), SEARCH_RESERVE if budget.left(True) > budget.left() else 0, window,
             f" · máx. {limits.max_requests} peticiones" if limits.max_requests is not None else "")

    client: SpotifyClient = client_factory()
    ctx = RunContext(conn, client, budget, limits, counters)
    try:
        # 0. Pistas con ID (historial): GET /tracks, sin búsqueda.
        try:
            _run_tracks_by_id(ctx)
        except SpotifyBlocked as exc:
            _handle_blocked(ctx, exc)
            return counters
        searching = True
        for step in ("recent", "multi", "tail_first", "artists_search", "tail"):
            if not searching:
                break
            try:
                if step == "artists_search":
                    _run_artist_phase(ctx, "search")
                else:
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
        # 6. Artistas con ID: no gastan búsquedas.
        try:
            _run_artist_phase(ctx, "by_id")
        except SpotifyBlocked as exc:
            _handle_blocked(ctx, exc)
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
    return counters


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


def run_lastfm(conn: psycopg.Connection, client: LastfmClient, limits: Limits) -> dict[str, int]:
    counters = {"done": 0, "not_found": 0, "error": 0}
    sync_tasks(conn)
    pending = _count_eligible(conn, "lastfm", "artist")
    log.info("Last.fm · en cola: %s artistas pendientes (2 llamadas por artista)%s",
             _fmt_int(pending), f" · máx. {limits.max_minutes:g} min" if limits.max_minutes else "")
    if not pending:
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
