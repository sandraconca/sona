"""Fase 6 · Playlists creadas desde Sona: «Obsesiones mensuales» y «Tus eras».

La web NO llama a Spotify ni tiene sus claves. Una acción de la propietaria
deja una petición en ``playlist_job`` (función ``api_playlist_request``, que
comprueba que es ella) y pg_net avisa a este servicio (``/api/playlist``,
protegido con el mismo secreto que el cron). Aquí se atiende:

* ``check``: comprueba en Spotify las canciones seleccionadas del mes (una
  petición por canción: en Development Mode no hay consultas por lotes) y
  dice cuáles no tienen ID de Spotify, no existen o no se pueden reproducir en
  España.
* ``create``: vuelve a comprobarlas y, si alguna falla y no se ha aceptado
  expresamente crearla incompleta, NO crea nada. Si todo va bien:
  1. registra la playlist como «creating» ANTES de llamar a Spotify;
  2. ``POST /me/playlists`` (privada) y guarda su ID en cuanto lo tiene;
  3. ``PUT /playlists/{id}/items`` con las canciones en orden (sustituye el
     contenido entero, así que repetirlo nunca duplica).
  Si el paso 3 falla, el siguiente intento reutiliza la MISMA playlist. Si
  falló entre 2 y el guardado del ID, se busca por nombre entre tus playlists
  antes de crear otra.
  Si ya está completa, otro guardado sustituye sus canciones por la selección
  actual del mes. Antes del congelado la selección puede cambiar; después,
  se usa siempre la definitiva. Cada actualización exige una acción de la usuaria.

Los IDs de Spotify se leen de ``dim_track`` al crear (no se congelan): un ID
que llegue más tarde se usa.

Tipos (``kind``): ``obsesiones_mensuales`` (hasta 30 canciones del mes con al
menos 2 escuchas, 17/11/2026; ``period`` = día 1 del mes) y ``eras`` (16/11/2026: 50 canciones de una era de Viaje en el
tiempo; ``period`` = inicio de la era; nombre con sus años, «2017-2019»; nunca
se congela). El flujo de comprobar y guardar es el mismo para los dos.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import psycopg
from psycopg.types.json import Jsonb

from .spotify import MARKET, SpotifyAuthError, SpotifyBlocked, SpotifyClient, SpotifyError, SpotifyFatalError

log = logging.getLogger(__name__)

KIND = "obsesiones_mensuales"
ERAS = "eras"
MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
          "octubre", "noviembre", "diciembre"]
REQUIRED_SCOPE = "playlist-modify-private"
PUBLIC_SCOPE = "playlist-modify-public"     # para actualizar una playlist que se ha hecho pública


class PlaylistIsPublic(Exception):
    """La playlist es pública en Spotify y la autorización no permite cambiar públicas."""
AUTH_ERROR_KEY = "spotify_auth_error"
MADRID = ZoneInfo("Europe/Madrid")


def playlist_name(month: date) -> str:
    """«octubre 2026»: formato «mes año» elegido por la propietaria (16/11/2026).

    Solo se usa al crear la playlist (y para encontrar una creada a medias): a
    las que ya existen se las sigue por su ID, aunque se renombren en Spotify.
    """
    return f"{MONTHS[month.month - 1]} {month.year}"


def playlist_description(month: date) -> str:
    # Sin «30»: desde el 17/11/2026 solo entran las de al menos 2 escuchas y
    # un mes puede quedarse con menos.
    return f"Tus canciones más escuchadas de {MONTHS[month.month - 1]} de {month.year} · creada por Sona"


@dataclass
class Song:
    rank: int
    track_key: int
    name: str
    artist: str
    spotify_id: str | None


def load_selection(conn: psycopg.Connection, month: date) -> list[Song]:
    """Selección congelada si existe; si no, la actual. IDs de Spotify de AHORA."""
    rows = conn.execute(
        """
        select o.rank, o.track_key, d.name, a.name, d.spotify_track_id
          from analytics.monthly_playlist_selection(%s) o
          join dim_track d using (track_key)
          join dim_artist a on a.artist_key = d.artist_key
         order by o.rank
        """, (month,)).fetchall()
    return [Song(*r) for r in rows]


def load_era_selection(conn: psycopg.Connection, era_from: date) -> list[Song]:
    """Las 50 de la era que empieza en ``era_from``, calculadas ahora. IDs de Spotify de AHORA."""
    rows = conn.execute(
        """
        select o.rank, o.track_key, d.name, a.name, d.spotify_track_id
          from analytics.era_selection(%s) o
          join dim_track d using (track_key)
          join dim_artist a on a.artist_key = d.artist_key
         order by o.rank
        """, (era_from,)).fetchall()
    return [Song(*r) for r in rows]


def era_names(conn: psycopg.Connection, era_from: date) -> tuple[str, str]:
    """(nombre de la playlist, descripción) de una era: «2017-2019» y su era de Viaje."""
    row = conn.execute(
        "select analytics.era_playlist_name(era_from, era_to), era_name from analytics.era_list() where era_from = %s",
        (era_from,)).fetchone()
    if not row:
        raise ValueError("Esa era ha cambiado: recarga la página.")
    name, era_name = row
    return name, f"Tus 50 canciones más escuchadas de {name}, tu era «{era_name}» · creada por Sona"


@dataclass(frozen=True)
class Kind:
    """Lo que cambia entre tipos de playlist: de dónde salen las canciones y cómo se llama."""
    load: Callable[[psycopg.Connection, date], list[Song]]
    names: Callable[[psycopg.Connection, date], tuple[str, str]]
    empty: str


KINDS: dict[str, Kind] = {
    KIND: Kind(load_selection, lambda _conn, m: (playlist_name(m), playlist_description(m)),
               "Ese mes no tiene canciones para guardar."),
    ERAS: Kind(load_era_selection, era_names, "Esa era no tiene canciones para guardar."),
}


def check_songs(client: SpotifyClient, songs: list[Song]) -> list[dict[str, Any]]:
    """Problemas de cada canción: sin ID, no existe en Spotify o no disponible en España."""
    problems = []
    for s in songs:
        reason = None
        if not s.spotify_id:
            reason = "sin_id"
        else:
            try:
                track = client.get(f"/tracks/{s.spotify_id}", market=MARKET)
                if track.get("is_playable") is False:
                    reason = "no_disponible"
            except SpotifyError as exc:
                if exc.status in (400, 404):
                    reason = "no_existe"
                else:
                    raise
        if reason:
            problems.append({"rank": s.rank, "track_key": s.track_key, "name": s.name, "artist": s.artist,
                             "reason": reason})
    return problems


def _record(conn: psycopg.Connection, month: date, kind: str = KIND) -> dict[str, Any] | None:
    row = conn.execute(
        "select status, playlist_id, url from spotify_playlist_created where kind = %s and period = %s",
        (kind, month)).fetchone()
    return {"status": row[0], "playlist_id": row[1], "url": row[2]} if row else None


def _find_by_name(client: SpotifyClient, name: str) -> dict[str, Any] | None:
    """Busca entre tus playlists una con ese nombre (por si se creó y no se llegó a guardar)."""
    offset = 0
    while offset < 500:
        page = client.get("/me/playlists", limit=50, offset=offset)
        for p in page.get("items") or []:
            if p and p.get("name") == name:
                return p
        if not page.get("next"):
            return None
        offset += 50
    return None


def replace_items(client: SpotifyClient, playlist_id: str, uris: list[str]) -> dict[str, Any]:
    """Sustituye canciones y orden de la playlist (PUT): repetirlo nunca duplica.

    Si Spotify lo rechaza (403) y la playlist es pública, lanza PlaylistIsPublic:
    lo normal es que la propietaria la hiciera pública y la autorización solo
    permita cambiar privadas (falta playlist-modify-public).
    """
    try:
        return client.send("PUT", f"/playlists/{playlist_id}/items", {"uris": uris})
    except SpotifyFatalError:
        try:
            is_public = bool(client.get(f"/playlists/{playlist_id}", fields="public").get("public"))
        except (SpotifyError, SpotifyFatalError):
            is_public = False          # no se sabe: se deja el error original
        if is_public:
            raise PlaylistIsPublic() from None
        raise


def create_playlist(conn: psycopg.Connection, client: SpotifyClient, month: date,
                    allow_incomplete: bool, kind: str = KIND) -> dict[str, Any]:
    """Crea o actualiza la playlist de ``kind`` para ``month`` (el periodo: mes o inicio de la era)."""
    spec = KINDS[kind]
    songs = spec.load(conn, month)
    if not songs:
        raise ValueError(spec.empty)
    rec = _record(conn, month, kind)

    # Siempre se comprueba justo antes: nada de crear una lista incompleta sin saberlo
    problems = check_songs(client, songs)
    if problems and not allow_incomplete:
        return {"status": "blocked", "problems": problems}
    bad = {p["track_key"] for p in problems}
    uris = [f"spotify:track:{s.spotify_id}" for s in songs if s.track_key not in bad]
    if not uris:
        return {"status": "blocked", "problems": problems}
    name, description = spec.names(conn, month)

    playlist_id, url = (rec or {}).get("playlist_id"), (rec or {}).get("url")
    if not playlist_id:
        previous_attempt = rec is not None            # «creating» sin ID: quizá Spotify la creó y no se guardó
        conn.execute(
            """
            insert into spotify_playlist_created (kind, period, name, description, status, tracks_expected, excluded)
            values (%s, %s, %s, %s, 'creating', %s, %s)
            on conflict (kind, period) do update set status = 'creating', tracks_expected = excluded.tracks_expected,
                   excluded = excluded.excluded, updated_at = now()
            """, (kind, month, name, description, len(songs), Jsonb(problems)))
        found = _find_by_name(client, name) if previous_attempt else None
        created = found or client.send("POST", "/me/playlists",
                                       {"name": name, "description": description, "public": False}, retry=False)
        playlist_id = created["id"]
        url = (created.get("external_urls") or {}).get("spotify") or f"https://open.spotify.com/playlist/{playlist_id}"
        conn.execute(
            "update spotify_playlist_created set playlist_id = %s, url = %s, status = 'created', updated_at = now() "
            "where kind = %s and period = %s", (playlist_id, url, kind, month))
        log.info("Playlist %s creada en Spotify (%s).", name, "reutilizada" if found else "nueva")

    try:
        result = replace_items(client, playlist_id, uris)
    except PlaylistIsPublic:
        conn.execute(
            "update spotify_playlist_created set last_error = %s where kind = %s and period = %s",
            ("Es pública en Spotify y falta el permiso para cambiar playlists públicas", kind, month))
        raise
    except Exception as exc:
        conn.execute(
            "update spotify_playlist_created set last_error = %s where kind = %s and period = %s",
            (f"No se pudieron añadir las canciones ({type(exc).__name__})", kind, month))
        raise
    conn.execute(
        """
        update spotify_playlist_created
           set status = 'complete', tracks_expected = %s, tracks_added = %s, excluded = %s, snapshot_id = %s, last_error = null,
               updated_at = now()
         where kind = %s and period = %s
        """, (len(songs), len(uris), Jsonb(problems), result.get("snapshot_id"), kind, month))
    return {"status": "complete", "url": url, "tracks": len(uris), "excluded": problems,
            "updated": bool(rec and rec.get("playlist_id"))}


def run_job(conn: psycopg.Connection, job_id: int,
            spotify_factory: Callable[[psycopg.Connection], SpotifyClient]) -> dict[str, Any]:
    """Atiende una petición de la web. Solo la toma si sigue en cola (un aviso repetido no la repite)."""
    row = conn.execute(
        """
        update playlist_job set status = 'running', started_at = now()
         where id = %s and status = 'queued'
        returning action, period, allow_incomplete, kind
        """, (job_id,)).fetchone()
    if not row:
        return {"status": "ignored"}
    action, month, allow_incomplete, kind = row
    result: dict[str, Any] | None = None
    error: str | None = None
    try:
        client = spotify_factory(conn)
        if action == "check":
            songs = KINDS[kind].load(conn, month)
            problems = check_songs(client, songs)
            result = {"checked": len(songs), "problems": problems}
        else:
            result = create_playlist(conn, client, month, allow_incomplete, kind)
    except SpotifyAuthError:
        error = "Spotify necesita que vuelvas a autorizar Sona: el permiso caducó o se retiró."
    except SpotifyBlocked as exc:
        error = f"Spotify pide esperar hasta las {exc.until.astimezone(MADRID).strftime('%H:%M')} (cuota de la cuenta)."
    except PlaylistIsPublic:
        error = ("Esta playlist es pública en Spotify y la autorización de Sona solo permite cambiar las privadas. "
                 "Vuelve a autorizar Spotify (permiso para playlists públicas) o hazla privada en Spotify.")
    except SpotifyFatalError:
        error = "Spotify no ha dado permiso para crear playlists. ¿Falta autorizar el permiso nuevo?"
    except Exception as exc:   # el detalle va al log; a la web, un mensaje sin datos internos
        log.error("Petición de playlist %s fallida: %s", job_id, exc)
        error = ("No se pudo guardar el contenido en Spotify: vuelve a intentarlo y se usará la misma playlist."
                 if action == "create" and (_record(conn, month, kind) or {}).get("playlist_id")
                 else "No se pudo completar la petición. Vuelve a intentarlo en unos minutos.")
    conn.execute(
        "update playlist_job set status = %s, result = %s, error = %s, finished_at = now() where id = %s",
        ("failed" if error else "done", Jsonb(result) if result is not None else None, error, job_id))
    return {"status": "failed" if error else "done"}


# ---------------------------------------------------------------------
# Cliente de Spotify del servicio de ingesta
# ---------------------------------------------------------------------

def vault_secret(conn: psycopg.Connection, name: str) -> str | None:
    """Secreto guardado en el Vault de Supabase (solo lo lee el servidor)."""
    if not conn.execute("select to_regclass('vault.decrypted_secrets') is not null").fetchone()[0]:
        return None
    row = conn.execute("select decrypted_secret from vault.decrypted_secrets where name = %s", (name,)).fetchone()
    return row[0] if row else None


def spotify_from_server(conn: psycopg.Connection, scope: str = REQUIRED_SCOPE) -> SpotifyClient:
    """Cliente con las claves de la app (entorno o Vault) y el refresh token de la base.

    Antes de llamar a Spotify comprueba que la autorización guardada incluye el
    permiso ``scope`` (por defecto, el de crear playlists privadas).
    """
    from .enrich import make_spotify_client

    client_id = os.environ.get("SPOTIFY_CLIENT_ID") or vault_secret(conn, "spotify_client_id")
    client_secret = os.environ.get("SPOTIFY_CLIENT_SECRET") or vault_secret(conn, "spotify_client_secret")
    if not client_id or not client_secret:
        raise RuntimeError("Faltan las claves de la app de Spotify en el Vault (configure-spotify-vault).")
    scopes = (conn.execute("select scopes from spotify_token where id = 1").fetchone() or [None])[0] or ""
    if scope not in scopes.split():
        raise SpotifyFatalError(f"La autorización guardada no incluye el permiso {scope}.")
    return make_spotify_client(conn, client_id, client_secret, os.environ.get("SPOTIFY_REFRESH_TOKEN", ""))
