"""Cliente de la API de Last.fm (solo lectura, con API key).

Responsabilidades:
* Respetar el rate limit: una pausa mínima entre peticiones.
* Reintentar con backoff exponencial ante fallos transitorios.
* Convertir las respuestas JSON en objetos Python sencillos (``Scrobble``).

El parseo está en funciones puras (``parse_*``) para poder probarlo con
respuestas guardadas, sin llamar a la API.
"""

from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import requests

log = logging.getLogger(__name__)

API_URL = "https://ws.audioscrobbler.com/2.0/"
PAGE_SIZE = 200  # máximo que admite user.getRecentTracks

# Códigos de error de Last.fm que son transitorios y merece la pena reintentar:
#  8 = operación fallida (error genérico del backend, frecuente)
# 11 = servicio caído · 16 = no disponible temporalmente · 29 = rate limit
RETRYABLE_CODES = frozenset({8, 11, 16, 29})

# Last.fm devuelve esta imagen (una estrella gris) cuando no tiene portada.
PLACEHOLDER_IMAGE_HASH = "2a96cbd8b46e442fc41c2b86b821562f"


class LastfmError(Exception):
    """Error devuelto por Last.fm (o HTTP) que no se ha podido resolver."""

    def __init__(self, code: int, message: str):
        super().__init__(f"Last.fm error {code}: {message}")
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Scrobble:
    played_at_utc: datetime
    artist_name: str
    artist_mbid: str | None
    track_name: str
    track_mbid: str | None
    album_name: str | None
    album_mbid: str | None
    image_url: str | None


@dataclass(frozen=True)
class RecentTracksPage:
    scrobbles: list[Scrobble]
    page: int
    total_pages: int
    total: int


@dataclass(frozen=True)
class UserInfo:
    registered_at: datetime | None
    playcount: int


# ---------------------------------------------------------------------
# Parseo (funciones puras)
# ---------------------------------------------------------------------

def _text(value: Any) -> str | None:
    """Last.fm mezcla cadenas y objetos {"#text": ...}. Devuelve texto o None."""
    if isinstance(value, dict):
        value = value.get("#text")
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def _best_image(images: Any) -> str | None:
    """Elige la portada más grande disponible, descartando la de relleno."""
    if not isinstance(images, list):
        return None
    by_size = {img.get("size"): _text(img) for img in images if isinstance(img, dict)}
    for size in ("extralarge", "large", "medium", "small"):
        url = by_size.get(size)
        if url and PLACEHOLDER_IMAGE_HASH not in url:
            return url
    return None


def parse_track(item: dict[str, Any]) -> Scrobble | None:
    """Convierte un elemento de ``recenttracks.track``. None si no es un scrobble válido."""
    # La pista que suena ahora no tiene fecha: no es (aún) un scrobble.
    if item.get("@attr", {}).get("nowplaying") == "true" or "date" not in item:
        return None

    artist = item.get("artist") or {}
    album = item.get("album") or {}
    artist_name = _text(artist) or _text(artist.get("name") if isinstance(artist, dict) else None)
    track_name = _text(item.get("name"))
    if not artist_name or not track_name:
        return None  # sin artista o sin título no hay nada que guardar

    uts = int(item["date"]["uts"])
    return Scrobble(
        played_at_utc=datetime.fromtimestamp(uts, tz=UTC),
        artist_name=artist_name,
        artist_mbid=_text(artist.get("mbid")) if isinstance(artist, dict) else None,
        track_name=track_name,
        track_mbid=_text(item.get("mbid")),
        album_name=_text(album),
        album_mbid=_text(album.get("mbid")) if isinstance(album, dict) else None,
        image_url=_best_image(item.get("image")),
    )


def parse_recent_tracks(payload: dict[str, Any]) -> RecentTracksPage:
    """Parsea la respuesta completa de ``user.getRecentTracks``."""
    block = payload["recenttracks"]
    attr = block.get("@attr", {})
    tracks = block.get("track", [])
    if isinstance(tracks, dict):  # con un único resultado Last.fm devuelve un objeto, no una lista
        tracks = [tracks]
    scrobbles = [s for s in (parse_track(t) for t in tracks) if s is not None]
    return RecentTracksPage(
        scrobbles=scrobbles,
        page=int(attr.get("page", 1)),
        total_pages=int(attr.get("totalPages", 0)),
        total=int(attr.get("total", 0)),
    )


def parse_user_info(payload: dict[str, Any]) -> UserInfo:
    """Parsea ``user.getInfo``: fecha de alta y nº total de scrobbles."""
    user = payload["user"]
    registered = user.get("registered") or {}
    unixtime = registered.get("unixtime") or registered.get("#text")
    return UserInfo(
        registered_at=datetime.fromtimestamp(int(unixtime), tz=UTC) if unixtime else None,
        playcount=int(user.get("playcount", 0)),
    )


def parse_top_tags(payload: dict[str, Any]) -> list[tuple[str, int]]:
    """Parsea ``artist.getTopTags``: lista de (tag, peso 0–100)."""
    tags = payload.get("toptags", {}).get("tag", [])
    if isinstance(tags, dict):
        tags = [tags]
    return [(t["name"], int(t.get("count") or 0)) for t in tags if _text(t.get("name"))]


def parse_artist_stats(payload: dict[str, Any]) -> tuple[int | None, int | None]:
    """Parsea ``artist.getInfo``: (oyentes, escuchas) globales del artista."""
    stats = (payload.get("artist") or {}).get("stats", {}) or {}
    as_int = lambda v: int(v) if v not in (None, "") else None  # noqa: E731
    return as_int(stats.get("listeners")), as_int(stats.get("playcount"))


def parse_artist_listeners(payload: dict[str, Any]) -> int | None:
    """Parsea ``artist.getInfo``: oyentes globales del artista."""
    return parse_artist_stats(payload)[0]


# ---------------------------------------------------------------------
# Cliente HTTP
# ---------------------------------------------------------------------

class LastfmClient:
    def __init__(
        self,
        api_key: str,
        user: str,
        *,
        session: requests.Session | None = None,
        min_interval: float = 0.25,   # ≤ 4 peticiones/s (Last.fm pide no pasar de 5/s)
        max_retries: int = 6,
        base_delay: float = 2.0,      # 2, 4, 8, 16, 32 s… (+/- 20 % aleatorio)
        timeout: float = 30.0,
        deadline_seconds: float | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.api_key = api_key
        self.user = user
        self.session = session or requests.Session()
        self.session.headers.setdefault("User-Agent", "sona-ingest/0.1 (dashboard personal)")
        self.min_interval = min_interval
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.timeout = timeout
        self._sleep = sleep
        self._clock = clock
        self._last_request = float("-inf")
        self._deadline = clock() + deadline_seconds if deadline_seconds is not None else None

    # -- utilidades internas ------------------------------------------

    def _redact(self, text: str) -> str:
        """Quita la API key de cualquier mensaje antes de escribirlo en el log."""
        return text.replace(self.api_key, "***") if self.api_key else text

    def _throttle(self) -> None:
        wait = self.min_interval - (self._clock() - self._last_request)
        if wait > 0:
            self._sleep(wait)
        self._last_request = self._clock()

    def _request(self, method: str, **params: Any) -> dict[str, Any]:
        """Llama a un método de la API con reintentos. Devuelve el JSON."""
        # La API de Last.fm decodifica los nombres DOS veces. Solo cambian con la
        # segunda decodificación "+" (→ espacio: "Florence + the Machine" se
        # convertía en "Florence   The Machine", otro artista) y "%" (→ otro
        # carácter); & / # ? comillas y acentos no. Se codifican una vez más
        # (primero el %, para no tocar el %2B que se añade después).
        params = {k: (v.replace("%", "%25").replace("+", "%2B") if k in ("artist", "track", "album") and isinstance(v, str)
                      else v)
                  for k, v in params.items()}
        query = {"method": method, "api_key": self.api_key, "format": "json", **params}
        last_error: Exception | None = None

        for attempt in range(1, self.max_retries + 1):
            self._throttle()
            remaining = self._deadline - self._clock() if self._deadline is not None else self.timeout
            if remaining <= 0:
                raise LastfmError(-1, "tiempo máximo de sincronización agotado; se reintentará el rango")
            try:
                resp = self.session.get(API_URL, params=query, timeout=min(self.timeout, remaining))
            except (requests.ConnectionError, requests.Timeout) as exc:
                last_error = LastfmError(-1, f"{type(exc).__name__}: {self._redact(str(exc))}")
            else:
                try:
                    payload = resp.json()
                except ValueError:
                    payload = None

                if isinstance(payload, dict) and "error" in payload:
                    code = int(payload["error"])
                    error = LastfmError(code, str(payload.get("message", "")))
                    if code not in RETRYABLE_CODES:
                        raise error  # p. ej. API key inválida o usuario inexistente
                    last_error = error
                elif resp.status_code == 429 or resp.status_code >= 500 or payload is None:
                    last_error = LastfmError(resp.status_code, "respuesta HTTP no válida")
                elif resp.status_code >= 400:
                    raise LastfmError(resp.status_code, "petición rechazada")
                else:
                    return payload

            if attempt == self.max_retries:
                break
            delay = min(self.base_delay * 2 ** (attempt - 1), 60.0) * random.uniform(0.8, 1.2)
            log.warning(
                "Last.fm %s falló (intento %d/%d): %s. Reintento en %.0f s",
                method, attempt, self.max_retries, last_error, delay,
            )
            self._sleep(delay)

        assert last_error is not None
        raise last_error

    # -- métodos públicos ----------------------------------------------

    def user_info(self) -> UserInfo:
        return parse_user_info(self._request("user.getInfo", user=self.user))

    def recent_tracks_page(
        self,
        page: int = 1,
        *,
        from_ts: int | None = None,
        to_ts: int | None = None,
        limit: int = PAGE_SIZE,
    ) -> RecentTracksPage:
        params: dict[str, Any] = {"user": self.user, "page": page, "limit": limit}
        if from_ts is not None:
            params["from"] = from_ts
        if to_ts is not None:
            params["to"] = to_ts
        return parse_recent_tracks(self._request("user.getRecentTracks", **params))

    def iter_recent_tracks(self, from_ts: int | None, to_ts: int | None) -> Iterator[RecentTracksPage]:
        """Recorre todas las páginas de un rango (Last.fm las da de más nueva a más antigua)."""
        first = self.recent_tracks_page(1, from_ts=from_ts, to_ts=to_ts)
        yield first
        for page in range(2, first.total_pages + 1):
            yield self.recent_tracks_page(page, from_ts=from_ts, to_ts=to_ts)

    def oldest_scrobble_at(self) -> datetime | None:
        """Fecha del primer scrobble: con limit=1, la última página es el más antiguo.

        Puede ser anterior a la fecha de alta (scrobbles importados o con el
        reloj mal), por eso no basta con ``registered``.
        """
        first = self.recent_tracks_page(1, limit=1)
        if first.total_pages == 0:
            return None
        last = self.recent_tracks_page(first.total_pages, limit=1)
        return last.scrobbles[-1].played_at_utc if last.scrobbles else None

    def artist_top_tags(self, artist: str) -> list[tuple[str, int]]:
        # Primero autocorrect=0: el nombre ya es el de Last.fm. Si no hay tags,
        # un segundo intento con autocorrect=1, que sigue las redirecciones de
        # Last.fm ("Ivan Ferreiro" → "Iván Ferreiro").
        tags = parse_top_tags(self._request("artist.getTopTags", artist=artist, autocorrect=0))
        if not tags:
            tags = parse_top_tags(self._request("artist.getTopTags", artist=artist, autocorrect=1))
        return tags

    def artist_stats(self, artist: str) -> tuple[int | None, int | None]:
        """(oyentes, escuchas) globales del artista en Last.fm."""
        return parse_artist_stats(self._request("artist.getInfo", artist=artist, autocorrect=0))

    def artist_listeners(self, artist: str) -> int | None:
        return self.artist_stats(artist)[0]
