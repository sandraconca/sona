"""Captura diaria de Spotify: GET /me/player/recently-played.

Sustituye al historial ampliado desde el 21/10/2026. En cada ejecución del
enriquecimiento (antes de las búsquedas):

1. ``capture``: pide las últimas escuchas (máx. 50) posteriores al último
   cursor guardado y las guarda en ``spotify_recent_play`` (hora, ID de
   pista, contexto desde el que sonó). Cuesta 1 GET del presupuesto diario.
   Cada llamada deja una fila en ``spotify_recent_run``; si llegan las 50
   completas puede haber un hueco (escuchas que ya no devuelve Spotify).

2. ``calibrate``: Last.fm marca cada scrobble con la hora de INICIO de la
   canción. No está claro si el played_at de Spotify es el inicio o el
   final: se mira con los datos. Para cada escucha, el scrobble más cercano
   de la misma canción, y se compara la diferencia con las dos hipótesis
   (inicio = played_at, o inicio = played_at − duración). Gana la de menor
   mediana.

3. ``match``: empareja cada escucha con un scrobble por la hora de inicio
   estimada, con las mismas reglas que el historial (history.classify:
   nivel A ±10 s, nivel B ±5 min con título y artista iguales) y 1 a 1.

4. ``assign``: las pistas emparejadas que aún no tienen ID de Spotify lo
   reciben con origen 'recently_played'. Si la escucha llegó en ESTA
   ejecución, la respuesta ya trae la pista completa (duración, álbum,
   portada): se aplica sin ninguna petición más. Si no, se guarda el ID y
   la pista queda en la cola para completarse por ID (sin búsqueda).
   No toca IDs manuales ni pistas ya enriquecidas.
"""

from __future__ import annotations

import bisect
import logging
import statistics
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg

from .db import get_state, set_state
from .history import assign_one_to_one, classify
from .normalize import norm_match
from .spotify import SpTrack, parse_track

log = logging.getLogger(__name__)

PAGE = 50
CURSOR_KEY = "spotify_recent_cursor"
CALIBRATION_KEY = "spotify_recent_calibration"
MIN_CALIBRATION = 20          # escuchas mínimas para fiarse de la calibración
CALIBRATION_WINDOW_S = 900    # para calibrar: el scrobble de la misma canción a ±15 min
MATCH_WINDOW_S = 300          # para emparejar: como el nivel B del historial (±5 min)
MATCH_LOOKBACK = timedelta(days=7)  # escuchas sin emparejar que se reintentan


@dataclass(frozen=True)
class RecentPlay:
    played_at: datetime
    track: SpTrack
    context_type: str | None
    context_uri: str | None


def parse_recently_played(payload: dict[str, Any]) -> list[RecentPlay]:
    """Respuesta de /me/player/recently-played → escuchas (función pura).
    Ignora elementos sin pista (Spotify a veces devuelve null) y episodios."""
    plays = []
    for item in payload.get("items") or []:
        track = item.get("track")
        if not track or not track.get("id") or track.get("type", "track") != "track":
            continue
        ctx = item.get("context") or {}
        played = datetime.fromisoformat(item["played_at"].replace("Z", "+00:00"))
        plays.append(RecentPlay(played, parse_track(track), ctx.get("type"), ctx.get("uri")))
    return plays


def estimated_start(played_at: datetime, duration_ms: int | None, mode: str) -> datetime:
    """Inicio estimado de la escucha según la calibración ('start' o 'end')."""
    if mode == "end" and duration_ms:
        return played_at - timedelta(milliseconds=duration_ms)
    return played_at


def choose_mode(diffs_start: list[float], diffs_end: list[float]) -> str:
    """La hipótesis cuyas diferencias con Last.fm tienen menor mediana (en valor absoluto)."""
    if not diffs_start or not diffs_end:
        return "end"   # sin datos: lo habitual en Spotify es que played_at marque el final
    m_start = statistics.median(abs(d) for d in diffs_start)
    m_end = statistics.median(abs(d) for d in diffs_end)
    return "start" if m_start < m_end else "end"


# ---------------------------------------------------------------------
# 1. Captura
# ---------------------------------------------------------------------

def capture(conn: psycopg.Connection, client, consume_get) -> tuple[int, dict[str, SpTrack]]:
    """Pide las últimas escuchas y las guarda. consume_get() descuenta 1 GET
    del presupuesto (lanza BudgetExhausted si no queda). Devuelve cuántas
    escuchas nuevas había y las pistas completas recibidas, por ID."""
    cursor = get_state(conn, CURSOR_KEY) or {}
    after_ms = cursor.get("after_ms")
    consume_get()
    params: dict[str, Any] = {"limit": PAGE}
    if after_ms:
        params["after"] = after_ms
    plays = parse_recently_played(client.get("/me/player/recently-played", **params))

    new = 0
    with conn.transaction():
        for p in plays:
            new += conn.execute(
                """
                insert into spotify_recent_play
                       (played_at_utc, spotify_track_id, duration_ms, track_match, artist_match, context_type, context_uri)
                values (%s, %s, %s, %s, %s, %s, %s)
                on conflict (played_at_utc) do nothing
                """,
                (p.played_at, p.track.id, p.track.duration_ms, norm_match(p.track.name),
                 norm_match(p.track.artists[0].name) if p.track.artists else None, p.context_type, p.context_uri),
            ).rowcount
        full = len(plays) >= PAGE
        conn.execute(
            "insert into spotify_recent_run (items, new_items, full_page, after_cursor) values (%s, %s, %s, %s)",
            (len(plays), new, full,
             datetime.fromtimestamp(after_ms / 1000, UTC) if after_ms else None),
        )
        # Cursor = la escucha más reciente recibida (sirve tanto si Spotify
        # devuelve las 50 más antiguas tras el cursor como las 50 más recientes)
        if plays:
            newest = max(p.played_at for p in plays)
            set_state(conn, CURSOR_KEY, {"after_ms": int(newest.timestamp() * 1000)})
    if full:
        log.warning("Spotify · recently-played: llegaron las %d completas: puede haber un hueco desde la "
                    "ejecución anterior (el cron no pasa con la frecuencia suficiente).", PAGE)
    log.info("Spotify · recently-played: %d escuchas, %d nuevas.", len(plays), new)
    return new, {p.track.id: p.track for p in plays}


# ---------------------------------------------------------------------
# 2. Calibración
# ---------------------------------------------------------------------

def calibrate(conn: psycopg.Connection) -> dict[str, Any]:
    """¿played_at es el inicio o el final? Se decide con los datos y se
    guarda en ingest_state (con las medianas, para poder revisarlo)."""
    rows = conn.execute(
        """
        select r.played_at_utc, r.duration_ms,
               (select f.played_at_utc
                  from fact_scrobble f join dim_track t using (track_key) join dim_artist a on a.artist_key = f.artist_key
                 where t.name_match = r.track_match and a.name_match = r.artist_match
                   and f.played_at_utc between r.played_at_utc - %(w)s * interval '1 second'
                                           and r.played_at_utc + %(w)s * interval '1 second'
                 order by abs(extract(epoch from f.played_at_utc - r.played_at_utc
                                      + coalesce(r.duration_ms, 0) / 2000.0 * interval '1 second'))
                 limit 1)
          from spotify_recent_play r
         where r.duration_ms is not null
        """,
        {"w": CALIBRATION_WINDOW_S},
    ).fetchall()
    d_start, d_end = [], []
    for played_at, duration_ms, scrobbled in rows:
        if scrobbled is None:
            continue
        d_start.append((scrobbled - played_at).total_seconds())
        d_end.append((scrobbled - (played_at - timedelta(milliseconds=duration_ms))).total_seconds())
    result = {
        "mode": choose_mode(d_start, d_end),
        "n": len(d_start),
        "mediana_abs_s_si_inicio": round(statistics.median(abs(d) for d in d_start), 1) if d_start else None,
        "mediana_abs_s_si_final": round(statistics.median(abs(d) for d in d_end), 1) if d_end else None,
        "fiable": len(d_start) >= MIN_CALIBRATION,
        "at": datetime.now(UTC).isoformat(),
    }
    set_state(conn, CALIBRATION_KEY, result)
    return result


# ---------------------------------------------------------------------
# 3. Emparejamiento
# ---------------------------------------------------------------------

def match(conn: psycopg.Connection, mode: str) -> Counter:
    """Empareja las escuchas sin scrobble de los últimos días."""
    plays = conn.execute(
        """
        select played_at_utc, duration_ms, track_match, artist_match
          from spotify_recent_play
         where scrobble_id is null and played_at_utc >= now() - %s
        """,
        (MATCH_LOOKBACK,),
    ).fetchall()
    if not plays:
        return Counter()
    starts = [(estimated_start(p, d, mode), p, t, a) for p, d, t, a in plays]
    lo = min(s[0] for s in starts) - timedelta(seconds=MATCH_WINDOW_S)
    hi = max(s[0] for s in starts) + timedelta(seconds=MATCH_WINDOW_S)
    scrobbles = conn.execute(
        """
        select f.scrobble_id, f.played_at_utc, t.name_match, a.name_match
          from fact_scrobble f join dim_track t using (track_key) join dim_artist a on a.artist_key = f.artist_key
         where f.played_at_utc between %s and %s
           and not exists (select 1 from spotify_recent_play r where r.scrobble_id = f.scrobble_id)
         order by f.played_at_utc
        """,
        (lo, hi),
    ).fetchall()
    times = [s[1] for s in scrobbles]

    # history.assign_one_to_one trabaja con IDs enteros: la escucha se
    # identifica por su posición en la lista.
    pairs = []
    window = timedelta(seconds=MATCH_WINDOW_S)
    for idx, (start, _played, s_track, s_artist) in enumerate(starts):
        i = bisect.bisect_left(times, start - window)
        while i < len(times) and times[i] <= start + window:
            scrobble_id, scrobbled, l_track, l_artist = scrobbles[i]
            diff = (scrobbled - start).total_seconds()
            tier = classify(diff, s_track, s_artist, l_track, l_artist)
            if tier:
                pairs.append((tier, diff, idx, scrobble_id))
            i += 1

    matches = assign_one_to_one(pairs)
    with conn.transaction():
        for idx, scrobble_id, _tier, diff in matches:
            conn.execute("update spotify_recent_play set scrobble_id = %s, diff_s = %s where played_at_utc = %s",
                         (scrobble_id, diff, starts[idx][1]))
    counts = Counter(m[2] for m in matches)
    counts["sin emparejar"] = len(plays) - len(matches)
    return counts


# ---------------------------------------------------------------------
# 4. IDs para las pistas nuevas
# ---------------------------------------------------------------------

def assign(conn: psycopg.Connection, fresh: dict[str, SpTrack], apply_track) -> Counter:
    """Da spotify_track_id (origen 'recently_played') a las pistas
    emparejadas que aún no tienen. apply_track(track_key, artist_key,
    artist_match, sp) aplica la pista completa (enrich._apply_track)."""
    rows = conn.execute(
        """
        select distinct on (t.track_key) t.track_key, t.artist_key, a.name_match, r.spotify_track_id
          from spotify_recent_play r
          join fact_scrobble f using (scrobble_id)
          join dim_track t on t.track_key = f.track_key
          join dim_artist a on a.artist_key = t.artist_key
         where t.spotify_track_id is null
           and t.spotify_id_source is distinct from 'manual'
           and not exists (select 1 from name_correction c where c.entity_type = 'track' and c.entity_key = t.track_key)
         order by t.track_key, r.played_at_utc desc
        """
    ).fetchall()
    stats: Counter = Counter()
    for track_key, artist_key, artist_match, spotify_id in rows:
        sp = fresh.get(spotify_id)
        if sp is not None:
            # La respuesta ya trae la pista completa: sin peticiones extra
            apply_track(track_key, artist_key, artist_match, sp)
            stats["completadas sin petición"] += 1
        else:
            with conn.transaction():
                conn.execute(
                    "update dim_track set spotify_track_id = %s, spotify_id_source = 'recently_played', "
                    "enrichment_status = 'pending', updated_at = now() where track_key = %s",
                    (spotify_id, track_key),
                )
                conn.execute(
                    "update enrichment_task set status = 'pending', attempts = 0, last_error = null, "
                    "next_attempt_at = null, updated_at = now() "
                    "where entity_type = 'track' and source = 'spotify' and entity_key = %s",
                    (track_key,),
                )
            stats["ID asignado (se completa por ID)"] += 1
    return stats


# ---------------------------------------------------------------------
# 5. Nombres de las playlists («Llegó por»)
# ---------------------------------------------------------------------

PLAYLISTS_PER_RUN = 3


def resolve_playlists(conn: psycopg.Connection, client, consume_get, limit: int = PLAYLISTS_PER_RUN) -> Counter:
    """Pide el nombre de las playlists desde las que sonaron escuchas y aún no
    conocemos (1 GET cada una, una sola vez). Las editoriales y algorítmicas de
    Spotify no se pueden leer en Development Mode: quedan como 'not_found' y la
    web dice «una playlist de Spotify»."""
    from .spotify import SpotifyError, SpotifyFatalError

    ids = [r[0] for r in conn.execute(
        """
        select distinct split_part(r.context_uri, ':', 3)
          from spotify_recent_play r
         where r.context_type = 'playlist'
           and not exists (select 1 from spotify_playlist p where p.playlist_id = split_part(r.context_uri, ':', 3))
         limit %s
        """,
        (limit,),
    ).fetchall()]
    stats: Counter = Counter()
    for pid in ids:
        consume_get()   # BudgetExhausted si no queda: se para aquí
        try:
            name = (client.get(f"/playlists/{pid}", fields="name") or {}).get("name")
            status = "done" if name else "not_found"
        except (SpotifyError, SpotifyFatalError) as exc:
            log.info("Playlist %s sin nombre (%s): se mostrará como «una playlist de Spotify».", pid, exc)
            name, status = None, "not_found"
        conn.execute(
            "insert into spotify_playlist (playlist_id, name, status) values (%s, %s, %s) "
            "on conflict (playlist_id) do update set name = excluded.name, status = excluded.status, fetched_at = now()",
            (pid, name, status),
        )
        stats[status] += 1
    return stats


# ---------------------------------------------------------------------
# Informe
# ---------------------------------------------------------------------

def coverage(conn: psycopg.Connection, since: datetime) -> dict[str, Any]:
    """¿Qué parte de los scrobbles desde `since` tiene su escucha capturada?"""
    total, matched = conn.execute(
        """
        select count(*), count(*) filter (where exists (select 1 from spotify_recent_play r
                                                         where r.scrobble_id = f.scrobble_id))
          from fact_scrobble f where f.played_at_utc >= %s
        """,
        (since,),
    ).fetchone()
    runs, full = conn.execute(
        "select count(*), count(*) filter (where full_page) from spotify_recent_run where run_at >= %s", (since,)
    ).fetchone()
    return {"scrobbles": total, "emparejados": matched,
            "pct": round(100 * matched / total, 1) if total else None,
            "llamadas": runs, "llamadas_con_50": full,
            "calibracion": get_state(conn, CALIBRATION_KEY)}
