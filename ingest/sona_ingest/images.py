"""Tamaños de imagen derivados de la URL (sin peticiones a Spotify).

Spotify sirve cada imagen desde i.scdn.co con un prefijo de 16 caracteres
que indica el tamaño, seguido del mismo identificador de imagen:

  portadas  ab67616d0000b273 = 640 · ab67616d00001e02 = 300 · ab67616d00004851 = 64
  artistas  ab6761610000e5eb = 640 · ab67616100005174 = 320 · ab6761610000f178 = 160

Antes de derivar nada se VERIFICA el patrón contra las entidades que ya
guardan los tres tamaños (los recibidos de la API desde la migración 0010):
mismo identificador en las tres URLs y prefijos que corresponden al tamaño.
Solo si todas cumplen (y hay muestras suficientes) se derivan las demás.

Last.fm pone el tamaño en la ruta: /i/u/300x300/<id> · /i/u/64s/<id>.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from dataclasses import dataclass

import psycopg

log = logging.getLogger(__name__)

SCDN = "https://i.scdn.co/image/"
PREFIXES = {
    "album": {"lg": "ab67616d0000b273", "md": "ab67616d00001e02", "sm": "ab67616d00004851"},
    "artist": {"lg": "ab6761610000e5eb", "md": "ab67616100005174", "sm": "ab6761610000f178"},
}
MIN_SAMPLES = 20
LASTFM_SIZE = re.compile(r"(/i/u/)(?:\d+x\d+|\d+s)(/)")


def split_scdn(url: str | None) -> tuple[str, str] | None:
    """URL de i.scdn.co → (prefijo de tamaño, identificador). None si no lo es."""
    if not url or not url.startswith(SCDN):
        return None
    rest = url[len(SCDN):]
    if len(rest) < 17:
        return None
    return rest[:16], rest[16:]


def derive_scdn(kind: str, large_url: str) -> tuple[str, str] | None:
    """URL grande → (mediana, pequeña), o None si el prefijo no es el esperado."""
    parts = split_scdn(large_url)
    if not parts or parts[0] != PREFIXES[kind]["lg"]:
        return None
    return SCDN + PREFIXES[kind]["md"] + parts[1], SCDN + PREFIXES[kind]["sm"] + parts[1]


def derive_lastfm(url: str | None) -> tuple[str, str] | None:
    """Portada de Last.fm → (300x300, 64s)."""
    if not url or "/i/u/" not in url or not LASTFM_SIZE.search(url):
        return None
    return LASTFM_SIZE.sub(r"\g<1>300x300\g<2>", url), LASTFM_SIZE.sub(r"\g<1>64s\g<2>", url)


@dataclass
class Verification:
    kind: str
    samples: int
    consistent: int
    problems: list[str]

    @property
    def ok(self) -> bool:
        return self.samples >= MIN_SAMPLES and self.consistent == self.samples


def verify(conn: psycopg.Connection, kind: str) -> Verification:
    table, lg, md, sm = (("dim_album", "cover_url", "cover_url_md", "cover_url_sm") if kind == "album"
                         else ("dim_artist", "image_url", "image_url_md", "image_url_sm"))
    rows = conn.execute(
        f"select {lg}, {md}, {sm} from {table} where {md} is not null and {sm} is not null and {lg} like %s",
        (SCDN + "%",),
    ).fetchall()
    consistent, problems = 0, []
    for large, medium, small in rows:
        parts = [split_scdn(u) for u in (large, medium, small)]
        expected = (PREFIXES[kind]["lg"], PREFIXES[kind]["md"], PREFIXES[kind]["sm"])
        if all(parts) and tuple(p[0] for p in parts) == expected and len({p[1] for p in parts}) == 1:
            consistent += 1
        elif len(problems) < 5:
            problems.append(f"{large} | {medium} | {small}")
    return Verification(kind, len(rows), consistent, problems)


def derive_image_sizes(conn: psycopg.Connection, apply: bool = True) -> Counter:
    """Verifica el patrón y, si se cumple, rellena los tamaños que falten."""
    stats: Counter = Counter()
    for kind in ("album", "artist"):
        v = verify(conn, kind)
        stats[f"{kind} · muestras con 3 tamaños"] = v.samples
        stats[f"{kind} · cumplen el patrón"] = v.consistent
        if not v.ok:
            log.warning("%s: patrón NO verificado (%d de %d cumplen; mínimo %d muestras). No se deriva nada.",
                        kind, v.consistent, v.samples, MIN_SAMPLES)
            for p in v.problems:
                log.warning("  no cumple: %s", p)
            continue
        table, key, lg, md, sm = (("dim_album", "album_key", "cover_url", "cover_url_md", "cover_url_sm")
                                  if kind == "album" else
                                  ("dim_artist", "artist_key", "image_url", "image_url_md", "image_url_sm"))
        rows = conn.execute(f"select {key}, {lg} from {table} where {lg} like %s and ({md} is null or {sm} is null)",
                            (SCDN + "%",)).fetchall()
        updates = [(d[0], d[1], k) for k, url in rows if (d := derive_scdn(kind, url))]
        stats[f"{kind} · derivadas de Spotify"] = len(updates)
        stats[f"{kind} · sin patrón conocido"] = len(rows) - len(updates)
        if apply and updates:
            with conn.transaction(), conn.cursor() as cur:
                cur.executemany(f"update {table} set {md} = %s, {sm} = %s where {key} = %s", updates)

    # Portadas de Last.fm (el tamaño va en la ruta)
    rows = conn.execute("select album_key, cover_url from dim_album "
                        "where cover_url like '%%/i/u/%%' and (cover_url_md is null or cover_url_sm is null)").fetchall()
    updates = [(d[0], d[1], k) for k, url in rows if (d := derive_lastfm(url))]
    stats["album · derivadas de Last.fm"] = len(updates)
    if apply and updates:
        with conn.transaction(), conn.cursor() as cur:
            cur.executemany("update dim_album set cover_url_md = %s, cover_url_sm = %s where album_key = %s", updates)
    return stats
