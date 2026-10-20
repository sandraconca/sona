"""Carga de scrobbles en Postgres, por conjuntos y de forma idempotente.

Flujo para cada lote:
1. Los scrobbles (ya normalizados en Python) se copian a una tabla temporal
   ``stg_scrobble`` con COPY, que es la forma más rápida de meter filas.
2. Con SQL se dan de alta las dimensiones que falten, en orden:
   artistas → álbumes → pistas.
3. Se insertan los hechos con ``ON CONFLICT DO NOTHING``: si el scrobble
   (mismo segundo + misma pista) ya estaba, se ignora. Por eso se puede
   reejecutar cualquier carga sin duplicar nada.

Debe llamarse dentro de una transacción (``with conn.transaction():``).
"""

from __future__ import annotations

from collections.abc import Iterable

import psycopg

from .lastfm import Scrobble
from .normalize import norm_match, norm_safe

_STAGING_DDL = """
create temp table if not exists stg_scrobble (
    played_at_utc  timestamptz not null,
    artist_name    text not null,
    artist_norm    text not null,
    artist_match   text not null,
    artist_mbid    text,
    track_name     text not null,
    track_norm     text not null,
    track_match    text not null,
    track_mbid     text,
    album_name     text,
    album_norm     text,
    album_match    text,
    album_mbid     text,
    image_url      text
) on commit delete rows
"""

_COLUMNS = (
    "played_at_utc, artist_name, artist_norm, artist_match, artist_mbid, "
    "track_name, track_norm, track_match, track_mbid, "
    "album_name, album_norm, album_match, album_mbid, image_url"
)

# Artistas nuevos. DISTINCT ON evita meter el mismo artista dos veces en una
# sola sentencia; si ya existía, solo se completa el MBID si faltaba.
_UPSERT_ARTISTS = """
insert into dim_artist (name, name_norm, name_match, lastfm_mbid)
select distinct on (artist_norm) artist_name, artist_norm, artist_match, artist_mbid
  from stg_scrobble
 order by artist_norm, (artist_mbid is null), played_at_utc desc
on conflict (name_norm) do update
   set lastfm_mbid = excluded.lastfm_mbid, updated_at = now()
 where dim_artist.lastfm_mbid is null and excluded.lastfm_mbid is not null
"""

# Álbumes nuevos (clave: artista de la pista + nombre). Se aprovecha la
# portada que trae Last.fm en cada scrobble; si el álbum ya existía, solo se
# rellenan portada y MBID si estaban vacíos.
_UPSERT_ALBUMS = """
insert into dim_album (artist_key, name, name_norm, name_match, lastfm_mbid, cover_url)
select distinct on (a.artist_key, s.album_norm)
       a.artist_key, s.album_name, s.album_norm, s.album_match, s.album_mbid, s.image_url
  from stg_scrobble s
  join dim_artist a on a.name_norm = s.artist_norm
 where s.album_norm is not null
 order by a.artist_key, s.album_norm, (s.image_url is null), (s.album_mbid is null), s.played_at_utc desc
on conflict (artist_key, name_norm) do update
   set cover_url   = coalesce(dim_album.cover_url, excluded.cover_url),
       lastfm_mbid = coalesce(dim_album.lastfm_mbid, excluded.lastfm_mbid),
       updated_at  = now()
 where (dim_album.cover_url is null and excluded.cover_url is not null)
    or (dim_album.lastfm_mbid is null and excluded.lastfm_mbid is not null)
"""

_UPSERT_TRACKS = """
insert into dim_track (artist_key, name, name_norm, name_match, lastfm_mbid)
select distinct on (a.artist_key, s.track_norm)
       a.artist_key, s.track_name, s.track_norm, s.track_match, s.track_mbid
  from stg_scrobble s
  join dim_artist a on a.name_norm = s.artist_norm
 order by a.artist_key, s.track_norm, (s.track_mbid is null), s.played_at_utc desc
on conflict (artist_key, name_norm) do update
   set lastfm_mbid = excluded.lastfm_mbid, updated_at = now()
 where dim_track.lastfm_mbid is null and excluded.lastfm_mbid is not null
"""

_INSERT_FACTS = """
insert into fact_scrobble (played_at_utc, track_key, artist_key, album_key)
select s.played_at_utc, t.track_key, a.artist_key, al.album_key
  from stg_scrobble s
  join dim_artist a      on a.name_norm = s.artist_norm
  join dim_track  t      on t.artist_key = a.artist_key and t.name_norm = s.track_norm
  left join dim_album al on al.artist_key = a.artist_key and al.name_norm = s.album_norm
on conflict (played_at_utc, track_key) do nothing
"""


def _to_row(s: Scrobble) -> tuple:
    return (
        s.played_at_utc,
        s.artist_name, norm_safe(s.artist_name), norm_match(s.artist_name), s.artist_mbid,
        s.track_name, norm_safe(s.track_name), norm_match(s.track_name), s.track_mbid,
        s.album_name, norm_safe(s.album_name), norm_match(s.album_name), s.album_mbid,
        s.image_url,
    )


def load_scrobbles(conn: psycopg.Connection, scrobbles: Iterable[Scrobble]) -> int:
    """Carga un lote de scrobbles. Devuelve cuántos eran nuevos."""
    rows = [_to_row(s) for s in scrobbles]
    if not rows:
        return 0

    with conn.cursor() as cur:
        cur.execute(_STAGING_DDL)
        cur.execute("truncate stg_scrobble")
        with cur.copy(f"copy stg_scrobble ({_COLUMNS}) from stdin") as copy:
            for row in rows:
                copy.write_row(row)

        cur.execute(_UPSERT_ARTISTS)
        cur.execute(_UPSERT_ALBUMS)
        cur.execute(_UPSERT_TRACKS)
        cur.execute(_INSERT_FACTS)
        return cur.rowcount
