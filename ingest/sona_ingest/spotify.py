"""Cliente de la Spotify Web API (Development Mode) y emparejamiento.

Restricciones de la app en Development Mode (2026) que condicionan todo:
* Sin endpoints batch: cada pista / artista se pide de una en una.
* Search devuelve como mucho 10 resultados.
* Cuota por cuenta: ante un 429 hay que esperar lo que diga ``Retry-After``.

Este módulo:
* Renueva el access token con el refresh token. Si Spotify devuelve un
  refresh token nuevo, lo entrega a ``on_new_refresh_token`` para guardarlo.
* Cuenta las peticiones (para el límite --max-requests).
* Convierte un 429 con espera larga en ``SpotifyBlocked``: quien llama
  apunta la hora y deja de usar Spotify hasta entonces.
* Elige el candidato correcto de una búsqueda (funciones puras, con tests).
"""

from __future__ import annotations

import base64
import logging
import random
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import requests

from .normalize import norm_match

log = logging.getLogger(__name__)

API = "https://api.spotify.com/v1"
TOKEN_URL = "https://accounts.spotify.com/api/token"
SEARCH_LIMIT = 10  # máximo en Development Mode
# Mercado fijo: España. Da las versiones disponibles aquí sin depender del
# país de la cuenta. "from_token" no sirve: en Development Mode Spotify ya
# no da el país de la cuenta y la búsqueda responde 403 (ver docs/proyecto.md).
MARKET = "ES"

# Un 429 con Retry-After de hasta este valor se espera dentro de la misma
# ejecución; si es mayor, se considera bloqueo y se deja para más tarde.
MAX_INLINE_WAIT_S = 30
# Si un 429 no trae Retry-After (pasa con QUOTA_EXCEEDED), se bloquea 1 h.
DEFAULT_BLOCK_S = 3600


class SpotifyError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(f"Spotify {status}: {message}")
        self.status = status


class SpotifyBlocked(Exception):
    """Spotify pide esperar mucho (cuota agotada). ``until`` = cuándo volver."""

    def __init__(self, until: datetime, retry_after_s: int, path: str = "", reason: str | None = None):
        super().__init__(f"Spotify bloqueado {retry_after_s} s, hasta {until.isoformat()}")
        self.until = until
        self.retry_after_s = retry_after_s
        self.path = path          # endpoint que dio el 429 (p. ej. /search)
        self.reason = reason      # p. ej. QUOTA_EXCEEDED


class SpotifyAuthError(Exception):
    """El refresh token no sirve (revocado o caducado)."""


class SpotifyFatalError(Exception):
    """Error de configuración (401/403: permisos, scopes…). No es culpa de una
    pista concreta: hay que parar la ejecución en vez de seguir gastando cuota."""


# ---------------------------------------------------------------------
# Datos ya parseados
# ---------------------------------------------------------------------

@dataclass(frozen=True)
class SpArtistRef:
    id: str
    name: str


@dataclass(frozen=True)
class SpAlbum:
    id: str
    name: str
    album_type: str | None          # album | single | compilation
    artists: list[SpArtistRef]
    release_date: date | None
    release_date_precision: str | None
    cover_url: str | None             # la mayor (≈ 640 px)
    total_tracks: int | None
    cover_md: str | None = None       # ≈ 300 px
    cover_sm: str | None = None       # ≈ 64 px


@dataclass(frozen=True)
class SpTrack:
    id: str
    name: str
    duration_ms: int | None
    explicit: bool | None
    artists: list[SpArtistRef]
    album: SpAlbum


@dataclass(frozen=True)
class SpArtist:
    id: str
    name: str
    image_url: str | None             # la mayor (≈ 640 px)
    genres: list[str]
    image_md: str | None = None       # ≈ 320 px
    image_sm: str | None = None       # ≈ 160 px


# ---------------------------------------------------------------------
# Parseo (funciones puras)
# ---------------------------------------------------------------------

def _image_sizes(images: Any) -> tuple[str | None, str | None, str | None]:
    """Spotify da cada imagen en varias resoluciones, cada una con su URL:
    portadas 640 / 300 / 64 px, artistas 640 / 320 / 160 px.
    Devuelve (grande, mediana ≈ 300 px, pequeña)."""
    imgs = [i for i in images or [] if i.get("url")]
    if not imgs:
        return None, None, None
    by_width = sorted(imgs, key=lambda i: (i.get("width") or 0))
    large, small = by_width[-1]["url"], by_width[0]["url"]
    medium = min(imgs, key=lambda i: abs((i.get("width") or 0) - 300))["url"]
    return large, medium, small


def _largest_image(images: Any) -> str | None:
    return _image_sizes(images)[0]


def parse_release_date(value: str | None, precision: str | None) -> date | None:
    """'1975' / '1975-10' / '1975-10-31' → date (día 1 si falta)."""
    if not value:
        return None
    parts = [int(p) for p in value.split("-")]
    try:
        return date(parts[0], parts[1] if len(parts) > 1 else 1, parts[2] if len(parts) > 2 else 1)
    except (ValueError, IndexError):
        return None


def _artist_refs(items: Any) -> list[SpArtistRef]:
    return [SpArtistRef(a["id"], a["name"]) for a in items or [] if a.get("id")]


def parse_album(obj: dict[str, Any]) -> SpAlbum:
    precision = obj.get("release_date_precision")
    return SpAlbum(
        id=obj["id"],
        name=obj["name"],
        album_type=obj.get("album_type"),
        artists=_artist_refs(obj.get("artists")),
        release_date=parse_release_date(obj.get("release_date"), precision),
        release_date_precision=precision,
        cover_url=_image_sizes(obj.get("images"))[0],
        total_tracks=obj.get("total_tracks"),
        cover_md=_image_sizes(obj.get("images"))[1],
        cover_sm=_image_sizes(obj.get("images"))[2],
    )


def parse_track(obj: dict[str, Any]) -> SpTrack:
    return SpTrack(
        id=obj["id"],
        name=obj["name"],
        duration_ms=obj.get("duration_ms"),
        explicit=obj.get("explicit"),
        artists=_artist_refs(obj.get("artists")),
        album=parse_album(obj["album"]),
    )


def parse_artist(obj: dict[str, Any]) -> SpArtist:
    return SpArtist(
        id=obj["id"],
        name=obj["name"],
        image_url=_image_sizes(obj.get("images"))[0],
        genres=list(obj.get("genres") or []),
        image_md=_image_sizes(obj.get("images"))[1],
        image_sm=_image_sizes(obj.get("images"))[2],
    )


def parse_track_search(payload: dict[str, Any]) -> list[SpTrack]:
    # Spotify a veces mete null en la lista de resultados: se ignoran.
    return [parse_track(t) for t in payload.get("tracks", {}).get("items", []) if t]


def parse_artist_search(payload: dict[str, Any]) -> list[SpArtist]:
    return [parse_artist(a) for a in payload.get("artists", {}).get("items", []) if a]


# ---------------------------------------------------------------------
# Emparejamiento (funciones puras)
# ---------------------------------------------------------------------

def pick_track(
    candidates: list[SpTrack],
    track_match: str,
    artist_match: str,
    album_matches: list[str] | None = None,
) -> SpTrack | None:
    """Elige el candidato que coincide con la pista de Last.fm.

    Condición obligatoria (normalización agresiva en AMBOS lados):
      * el título coincide, y
      * alguno de los artistas del candidato coincide con el de Last.fm.
    Si ninguno cumple → None (not_found): mejor sin dato que con uno falso.

    Entre los válidos se prefiere, por este orden:
      1. el álbum con el que la escuchas en Last.fm (album_matches),
      2. que no sea un recopilatorio,
      3. el orden de relevancia de Spotify.
    """
    album_matches = album_matches or []
    valid = [
        c for c in candidates
        if norm_match(c.name) == track_match
        and any(norm_match(a.name) == artist_match for a in c.artists)
    ]
    if not valid:
        return None

    def preference(indexed: tuple[int, SpTrack]) -> tuple[int, int, int]:
        pos, c = indexed
        same_album = norm_match(c.album.name) in album_matches
        compilation = c.album.album_type == "compilation"
        return (0 if same_album else 1, 1 if compilation else 0, pos)

    return min(enumerate(valid), key=preference)[1]


def pick_artist(candidates: list[SpArtist], artist_match: str) -> SpArtist | None:
    """Primer artista (por relevancia) cuyo nombre coincide exactamente."""
    return next((c for c in candidates if norm_match(c.name) == artist_match), None)


def _quote(text: str) -> str:
    return text.replace('"', " ")


# ---------------------------------------------------------------------
# Cliente HTTP
# ---------------------------------------------------------------------

class SpotifyClient:
    def __init__(
        self,
        client_id: str,
        client_secret: str,
        refresh_token: str,
        *,
        on_new_refresh_token: Callable[[str], None] | None = None,
        session: requests.Session | None = None,
        min_interval: float = 0.35,
        max_retries: int = 5,
        timeout: float = 30.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.client_id = client_id
        self.client_secret = client_secret
        self.refresh_token = refresh_token
        self.on_new_refresh_token = on_new_refresh_token
        self.session = session or requests.Session()
        self.min_interval = min_interval
        self.max_retries = max_retries
        self.timeout = timeout
        self._sleep = sleep
        self._clock = clock
        self._last_request = float("-inf")
        self._access_token: str | None = None
        self.requests_made = 0  # peticiones a la API (no cuenta la renovación del token)
        self.search_requests = 0  # de ellas, búsquedas (/search): la cuota de búsqueda va aparte
        self.requests_by_path: dict[str, int] = {}  # "/search", "/tracks", "/artists"… (para medir cuotas)
        self.first_search_at: datetime | None = None

    # -- token ---------------------------------------------------------

    def refresh_access_token(self) -> None:
        basic = base64.b64encode(f"{self.client_id}:{self.client_secret}".encode()).decode()
        resp = self.session.post(
            TOKEN_URL,
            data={"grant_type": "refresh_token", "refresh_token": self.refresh_token},
            headers={"Authorization": f"Basic {basic}"},
            timeout=self.timeout,
        )
        if resp.status_code in (400, 401):
            raise SpotifyAuthError(f"Spotify rechazó el refresh token ({resp.status_code}).")
        if resp.status_code != 200:
            raise SpotifyError(resp.status_code, "no se pudo renovar el access token")
        data = resp.json()
        self._access_token = data["access_token"]
        new_refresh = data.get("refresh_token")
        if new_refresh and new_refresh != self.refresh_token:
            self.refresh_token = new_refresh
            log.info("Spotify ha rotado el refresh token: se guarda el nuevo en la base.")
            if self.on_new_refresh_token:
                self.on_new_refresh_token(new_refresh)

    # -- peticiones ----------------------------------------------------

    def _throttle(self) -> None:
        wait = self.min_interval - (self._clock() - self._last_request)
        if wait > 0:
            self._sleep(wait)
        self._last_request = self._clock()

    def get(self, path: str, **params: Any) -> dict[str, Any]:
        if self._access_token is None:
            self.refresh_access_token()

        refreshed = False
        for attempt in range(1, self.max_retries + 1):
            self._throttle()
            self.requests_made += 1
            family = "/" + path.strip("/").split("/")[0]
            self.requests_by_path[family] = self.requests_by_path.get(family, 0) + 1
            if path == "/search":
                self.search_requests += 1
                self.first_search_at = self.first_search_at or datetime.now(UTC)
            try:
                resp = self.session.get(
                    f"{API}{path}", params=params, timeout=self.timeout,
                    headers={"Authorization": f"Bearer {self._access_token}"},
                )
            except (requests.ConnectionError, requests.Timeout) as exc:
                error: Exception = SpotifyError(-1, type(exc).__name__)
            else:
                if resp.status_code == 200:
                    return resp.json()
                if resp.status_code == 204:   # sin contenido (p. ej., no suena nada)
                    return {}
                if resp.status_code == 401 and not refreshed:  # access token caducado
                    self.refresh_access_token()
                    refreshed = True
                    continue
                if resp.status_code == 429:
                    retry_after = int(resp.headers.get("Retry-After") or DEFAULT_BLOCK_S)
                    if retry_after > MAX_INLINE_WAIT_S:
                        try:
                            reason = resp.json().get("error", {}).get("reason")
                        except (ValueError, AttributeError):
                            reason = None
                        raise SpotifyBlocked(datetime.now(UTC) + timedelta(seconds=retry_after), retry_after,
                                             path, reason)
                    log.warning("Spotify 429: espero %d s", retry_after)
                    self._sleep(retry_after + 1)
                    continue
                if resp.status_code == 404:
                    raise SpotifyError(404, "no existe")
                if resp.status_code in (401, 403):
                    raise SpotifyFatalError(f"Spotify {resp.status_code} en {path}: {resp.text[:200]}")
                if resp.status_code < 500:
                    raise SpotifyError(resp.status_code, resp.text[:200])
                error = SpotifyError(resp.status_code, "error del servidor")

            if attempt == self.max_retries:
                raise error
            delay = min(2.0 * 2 ** (attempt - 1), 60.0) * random.uniform(0.8, 1.2)
            log.warning("Spotify %s falló (intento %d/%d): %s. Reintento en %.0f s",
                        path, attempt, self.max_retries, error, delay)
            self._sleep(delay)
        raise SpotifyError(-1, "reintentos agotados")

    def send(self, method: str, path: str, body: dict[str, Any], *, retry: bool = True) -> dict[str, Any]:
        """Escritura (POST / PUT) con el mismo trato de errores que ``get``.

        ``retry=False`` para lo que NO es idempotente (crear una playlist): ante
        un fallo de red o un 5xx no se repite, porque Spotify podría haberla
        creado ya; quien llama lo resuelve en el siguiente intento.
        """
        if self._access_token is None:
            self.refresh_access_token()
        refreshed = False
        attempts = self.max_retries if retry else 1
        for attempt in range(1, attempts + 1):
            self._throttle()
            self.requests_made += 1
            family = "/" + path.strip("/").split("/")[0]
            self.requests_by_path[family] = self.requests_by_path.get(family, 0) + 1
            try:
                resp = self.session.request(
                    method, f"{API}{path}", json=body, timeout=self.timeout,
                    headers={"Authorization": f"Bearer {self._access_token}"},
                )
            except (requests.ConnectionError, requests.Timeout) as exc:
                error: Exception = SpotifyError(-1, type(exc).__name__)
            else:
                if resp.status_code in (200, 201):
                    return resp.json() if resp.content else {}
                if resp.status_code == 401 and not refreshed:   # access token caducado: se renueva y se repite
                    self.refresh_access_token()
                    refreshed = True
                    continue
                if resp.status_code == 429:
                    retry_after = int(resp.headers.get("Retry-After") or DEFAULT_BLOCK_S)
                    raise SpotifyBlocked(datetime.now(UTC) + timedelta(seconds=retry_after), retry_after, path)
                if resp.status_code in (401, 403):
                    raise SpotifyFatalError(f"Spotify {resp.status_code} en {path}: {resp.text[:200]}")
                if resp.status_code < 500:
                    raise SpotifyError(resp.status_code, resp.text[:300])
                error = SpotifyError(resp.status_code, "error del servidor")
            if attempt == attempts:
                raise error
            delay = min(2.0 * 2 ** (attempt - 1), 30.0) * random.uniform(0.8, 1.2)
            log.warning("Spotify %s %s falló (intento %d/%d): %s. Reintento en %.0f s",
                        method, path, attempt, attempts, error, delay)
            self._sleep(delay)
        raise SpotifyError(-1, "reintentos agotados")

    # -- métodos de alto nivel ------------------------------------------

    def search_tracks(self, track_match: str, artist_match: str) -> list[SpTrack]:
        q = f'track:"{_quote(track_match)}" artist:"{_quote(artist_match)}"'
        payload = self.get("/search", q=q, type="track", limit=SEARCH_LIMIT, market=MARKET)
        return parse_track_search(payload)

    def search_artists(self, artist_match: str) -> list[SpArtist]:
        q = f'artist:"{_quote(artist_match)}"'
        return parse_artist_search(self.get("/search", q=q, type="artist", limit=SEARCH_LIMIT, market=MARKET))

    def track(self, track_id: str) -> SpTrack:
        return parse_track(self.get(f"/tracks/{track_id}", market=MARKET))

    def artist(self, artist_id: str) -> SpArtist:
        return parse_artist(self.get(f"/artists/{artist_id}"))
