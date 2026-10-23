"""Historial ampliado de Spotify (Extended Streaming History).

Tres pasos, separados a propósito:

1. ``load_history``: carga los JSON (data/spotify_history/) en
   ``spotify_history_track`` (nombres por URI) y ``fact_stream`` (una fila
   por escucha). Idempotente. Privacidad: descarta ip_addr, conn_country,
   incognito_mode y offline_timestamp; de platform solo la familia; fuera
   podcasts y audiolibros.

   Las tablas están compactadas (migración 0009): URI → history_track_key,
   textos repetidos → stream_code. Para leer, vistas v_stream y
   v_history_match con las columnas de siempre.

2. ``match_history``: cruza cada escucha (≥ 30 s) con un scrobble de Last.fm
   por la hora de inicio (ts − ms_played ≈ played_at_utc). Guarda el
   resultado en ``history_match``. No toca dim_track.
     * Nivel A (|dif| ≤ 10 s): basta con que coincida el título O el artista
       (normalización agresiva) o que título+artista se parezcan (Last.fm
       autocorrige nombres: cirílico, dúos…). Si coinciden ambos → 'A',
       si no → 'A_aprox'.
     * Nivel B (10 s < |dif| ≤ 5 min): título Y artista iguales. La cola
       larga de diferencias son pausas: ms_played no cuenta el tiempo en
       pausa, así que el inicio calculado sale más tarde que el real.
     * 1 a 1: cada escucha y cada scrobble se emparejan como mucho una vez;
       se asignan primero los mejores (nivel, luego menor diferencia).

3. ``write_history_report``: informe para revisar ANTES de asignar IDs a
   dim_track (cobertura, conflictos con las búsquedas, nivel C…).
"""

from __future__ import annotations

import bisect
import json
import logging
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from difflib import SequenceMatcher
from pathlib import Path

import psycopg

from .config import REPO_ROOT
from .normalize import norm_match

log = logging.getLogger(__name__)

HISTORY_DIR = REPO_ROOT / "data" / "spotify_history"
MIN_MS = 30_000                 # Last.fm no scrobblea por debajo de 30 s
TIER_A_S = 10                   # margen del nivel A
TIER_B_S = 300                  # margen del nivel B (5 min)
SIMILARITY_MIN = 0.7            # similitud aproximada de "título artista" para el nivel A
TIER_RANK = {"A": 0, "A_aprox": 1, "B": 2}
TIER_CODE = {"A": "A", "A_aprox": "a", "B": "B"}   # history_match.tier es un "char"


# ---------------------------------------------------------------------
# 1. Carga
# ---------------------------------------------------------------------

def platform_family(raw: str | None) -> str | None:
    """'iOS 12.1 (iPhone10,6)' → 'ios'. Sin modelo de dispositivo."""
    if not raw:
        return None
    p = raw.strip().lower()
    for prefix, family in (("ios", "ios"), ("android", "android"), ("windows", "windows"),
                           ("os x", "macos"), ("osx", "macos"), ("mac", "macos"), ("linux", "linux"),
                           ("web_player", "web"), ("webplayer", "web"), ("cast", "cast"),
                           ("partner", "partner")):
        if p.startswith(prefix):
            return family
    if p.startswith(("not_applicable", "unknown")):
        return None
    return "otra"


@dataclass(frozen=True)
class StreamRow:
    ended_at: datetime
    started_at: datetime
    ms_played: int
    uri: str
    track_name: str | None
    artist_name: str | None
    album_name: str | None
    platform: str | None
    shuffle: bool | None
    skipped: bool | None
    offline: bool | None
    reason_start: str | None
    reason_end: str | None


def parse_record(r: dict) -> StreamRow | None:
    """Un registro del JSON → StreamRow, o None si no es una pista (podcast,
    audiolibro…). Los campos sensibles ni se leen."""
    uri = r.get("spotify_track_uri")
    if not uri or not r.get("ts"):
        return None
    ended = datetime.fromisoformat(r["ts"].replace("Z", "+00:00")).astimezone(UTC)
    ms = int(r.get("ms_played") or 0)
    return StreamRow(
        ended_at=ended,
        started_at=ended - timedelta(milliseconds=ms),
        ms_played=ms,
        uri=uri,
        track_name=r.get("master_metadata_track_name"),
        artist_name=r.get("master_metadata_album_artist_name"),  # pese al nombre, es el artista de la pista
        album_name=r.get("master_metadata_album_album_name"),
        platform=platform_family(r.get("platform")),
        shuffle=r.get("shuffle"),
        skipped=r.get("skipped"),
        offline=r.get("offline"),
        reason_start=r.get("reason_start"),
        reason_end=r.get("reason_end"),
    )


def read_history(directory: Path = HISTORY_DIR) -> tuple[list[StreamRow], Counter]:
    stats: Counter = Counter()
    rows = []
    files = sorted(directory.glob("Streaming_History_Audio_*.json"))
    if not files:
        raise SystemExit(f"No hay ficheros Streaming_History_Audio_*.json en {directory}")
    for f in files:
        for r in json.loads(f.read_text(encoding="utf-8")):
            stats["registros"] += 1
            row = parse_record(r)
            if row is None:
                stats["descartados (podcast/audiolibro)"] += 1
            else:
                rows.append(row)
    stats["ficheros"] = len(files)
    return rows, stats


def load_history(conn: psycopg.Connection, directory: Path = HISTORY_DIR) -> dict:
    rows, stats = read_history(directory)
    # Nombres por URI (el último visto gana; en la práctica no cambian)
    tracks: dict[str, tuple] = {}
    for r in rows:
        tracks[r.uri] = (r.uri, r.track_name, r.artist_name, r.album_name,
                         norm_match(r.track_name), norm_match(r.artist_name))

    with conn.transaction():
        conn.execute(
            """
            create temp table stg_history_track (
                spotify_track_uri text, track_name text, artist_name text, album_name text,
                track_match text, artist_match text
            ) on commit drop
            """
        )
        with conn.cursor() as cur:
            with cur.copy("copy stg_history_track from stdin") as copy:
                for t in tracks.values():
                    copy.write_row(t)
        conn.execute(
            """
            insert into spotify_history_track (spotify_track_uri, track_name, artist_name, album_name,
                                               track_match, artist_match)
            select * from stg_history_track
            on conflict (spotify_track_uri) do update
               set track_name = excluded.track_name, artist_name = excluded.artist_name,
                   album_name = excluded.album_name, track_match = excluded.track_match,
                   artist_match = excluded.artist_match
            """
        )
        conn.execute(
            """
            create temp table stg_stream (
                ended_at_utc timestamptz, started_at_utc timestamptz, ms_played int, spotify_track_uri text,
                platform text, shuffle boolean, skipped boolean, offline boolean, reason_start text, reason_end text
            ) on commit drop
            """
        )
        with conn.cursor() as cur:
            with cur.copy("copy stg_stream from stdin") as copy:
                for r in rows:
                    copy.write_row((r.ended_at, r.started_at, r.ms_played, r.uri, r.platform, r.shuffle,
                                    r.skipped, r.offline, r.reason_start, r.reason_end))
        # Códigos nuevos (plataformas o motivos que no existieran aún)
        conn.execute(
            """
            insert into stream_code (kind, value)
            select distinct k, v from (
                select 'platform' as k, platform as v from stg_stream
                union all select 'reason_start', reason_start from stg_stream
                union all select 'reason_end', reason_end from stg_stream
            ) x where v is not null
            on conflict (kind, value) do nothing
            """
        )
        inserted = conn.execute(
            """
            insert into fact_stream (ended_at_utc, ms_played, history_track_key, platform, reason_start,
                                     reason_end, shuffle, skipped, offline)
            select s.ended_at_utc, s.ms_played, h.history_track_key, p.code, rs.code, re.code,
                   s.shuffle, s.skipped, s.offline
              from stg_stream s
              join spotify_history_track h using (spotify_track_uri)
              left join stream_code p  on p.kind = 'platform'     and p.value  = s.platform
              left join stream_code rs on rs.kind = 'reason_start' and rs.value = s.reason_start
              left join stream_code re on re.kind = 'reason_end'   and re.value = s.reason_end
            on conflict (ended_at_utc, history_track_key) do nothing
            """
        ).rowcount

    stats["pistas (escuchas)"] = len(rows)
    stats["filas nuevas en fact_stream"] = inserted
    stats["URIs distintas"] = len(tracks)
    return dict(stats)


# ---------------------------------------------------------------------
# 2. Cruce con Last.fm
# ---------------------------------------------------------------------

def similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio()


def classify(diff_s: float, s_track: str | None, s_artist: str | None,
             l_track: str | None, l_artist: str | None) -> str | None:
    """Nivel del par escucha/scrobble, o None si no se empareja."""
    title_eq = bool(s_track) and s_track == l_track
    artist_eq = bool(s_artist) and s_artist == l_artist
    # Un título contiene al otro: "yellow flicker beat" ⊂ "yellow flicker beat from the hunger games…"
    title_contained = bool(s_track) and bool(l_track) and (s_track in l_track or l_track in s_track)
    d = abs(diff_s)
    if d <= TIER_A_S:
        if title_eq and artist_eq:
            return "A"
        if title_eq or similarity(f"{s_track} {s_artist}", f"{l_track} {l_artist}") >= SIMILARITY_MIN:
            return "A_aprox"
        # Solo coincide el artista: además un título debe contener al otro. Sin
        # esto se emparejaban pistas vecinas del mismo disco (decisión 23/10).
        if artist_eq and title_contained:
            return "A_aprox"
        return None
    if d <= TIER_B_S and title_eq and artist_eq:
        return "B"
    return None


def assign_one_to_one(pairs: list[tuple[str, float, int, int]]) -> list[tuple[int, int, str, float]]:
    """pairs = (tier, diff_s, stream_id, scrobble_id). Asigna primero los
    mejores (nivel, |diferencia|) sin repetir escucha ni scrobble."""
    used_streams, used_scrobbles, result = set(), set(), []
    for tier, diff, stream_id, scrobble_id in sorted(pairs, key=lambda p: (TIER_RANK[p[0]], abs(p[1]))):
        if stream_id in used_streams or scrobble_id in used_scrobbles:
            continue
        used_streams.add(stream_id)
        used_scrobbles.add(scrobble_id)
        result.append((stream_id, scrobble_id, tier, diff))
    return result


def match_history(conn: psycopg.Connection) -> Counter:
    """Calcula history_match de cero. No escribe en dim_track."""
    scrobbles = conn.execute(
        """
        select f.scrobble_id, f.played_at_utc, t.name_match, a.name_match
          from fact_scrobble f join dim_track t using (track_key) join dim_artist a on a.artist_key = f.artist_key
         order by f.played_at_utc
        """
    ).fetchall()
    times = [s[1] for s in scrobbles]
    streams = conn.execute(
        """
        select s.stream_id, s.started_at_utc, h.track_match, h.artist_match
          from v_stream s join spotify_history_track h using (history_track_key)
         where s.ms_played >= %s
        """,
        (MIN_MS,),
    ).fetchall()

    window = timedelta(seconds=TIER_B_S)
    pairs = []
    for stream_id, started, s_track, s_artist in streams:
        i = bisect.bisect_left(times, started - window)
        while i < len(times) and times[i] <= started + window:
            scrobble_id, played, l_track, l_artist = scrobbles[i]
            diff = (played - started).total_seconds()
            tier = classify(diff, s_track, s_artist, l_track, l_artist)
            if tier:
                pairs.append((tier, diff, stream_id, scrobble_id))
            i += 1

    matches = assign_one_to_one(pairs)
    with conn.transaction():
        conn.execute("delete from history_match")
        with conn.cursor() as cur:
            with cur.copy("copy history_match (stream_id, scrobble_id, tier, diff_s) from stdin") as copy:
                for stream_id, scrobble_id, tier, diff in matches:
                    copy.write_row((stream_id, scrobble_id, TIER_CODE[tier], diff))
    counts = Counter(m[2] for m in matches)
    counts["escuchas candidatas (>= 30 s)"] = len(streams)
    return counts


# ---------------------------------------------------------------------
# 2b. Aplicar los IDs a dim_track
# ---------------------------------------------------------------------

def apply_history_ids(conn: psycopg.Connection) -> Counter:
    """Asigna spotify_track_id desde el historial (decisión del 23/10):

    * 'history': la URI más frecuente entre los scrobbles emparejados por
      hora. Gana sobre el ID que viniera de la búsqueda.
    * 'history_name' (nivel C): pistas sin emparejamiento por hora cuyo
      título y artista normalizados coinciden con una URI que realmente
      escuchaste (la más escuchada de las que coinciden).
    No toca los IDs manuales (name_correction / spotify_id_source = 'manual').

    Las pistas cuyo ID cambia (o es nuevo) vuelven a la cola como 'pending':
    el enriquecimiento las completará con GET /tracks/{id}, sin búsqueda.
    """
    stats: Counter = Counter()
    with conn.transaction():
        conn.execute(_PROPOSED_SQL)
        conn.execute(
            """
            create temp table tmp_new_ids on commit drop as
            select u.track_key, split_part(u.spotify_track_uri, ':', 3) as spotify_id, 'history'::text as source
              from tmp_track_uri u where u.rk = 1
            """
        )
        conn.execute(
            """
            insert into tmp_new_ids (track_key, spotify_id, source)
            select t.track_key, split_part(c.spotify_track_uri, ':', 3), 'history_name'
              from dim_track t
              join dim_artist a using (artist_key)
              cross join lateral (
                    select h.spotify_track_uri
                      from spotify_history_track h
                     where h.track_match = t.name_match and h.artist_match = a.name_match
                     order by (select count(*) from fact_stream s where s.history_track_key = h.history_track_key) desc,
                              h.spotify_track_uri
                     limit 1
                   ) c
             where not exists (select 1 from tmp_new_ids n where n.track_key = t.track_key)
            """
        )
        # Las correcciones manuales mandan
        conn.execute(
            """
            delete from tmp_new_ids n
             using dim_track t
             where t.track_key = n.track_key
               and (t.spotify_id_source = 'manual'
                    or exists (select 1 from name_correction c where c.entity_type = 'track' and c.entity_key = n.track_key))
            """
        )
        for source, kind, n in conn.execute(
            """
            select n.source,
                   case when t.spotify_track_id is null then 'nuevo'
                        when t.spotify_track_id = n.spotify_id then 'igual'
                        else 'cambia' end,
                   count(*)
              from tmp_new_ids n join dim_track t using (track_key)
             group by 1, 2
            """
        ).fetchall():
            stats[f"{source} · {kind}"] = n

        # A la cola (pending) las que hay que completar con GET /tracks/{id}:
        # ID nuevo, ID distinto, o pistas sin enriquecer todavía.
        conn.execute(
            """
            update enrichment_task q
               set status = 'pending', attempts = 0, last_error = null, next_attempt_at = null, updated_at = now()
              from tmp_new_ids n join dim_track t using (track_key)
             where q.entity_type = 'track' and q.source = 'spotify' and q.entity_key = n.track_key
               and (t.spotify_track_id is distinct from n.spotify_id or q.status <> 'done')
            """
        )
        conn.execute(
            """
            update dim_track t
               set spotify_track_id = n.spotify_id,
                   spotify_id_source = n.source,
                   enrichment_status = case when t.spotify_track_id = n.spotify_id then t.enrichment_status
                                            else 'pending' end,
                   updated_at = now()
              from tmp_new_ids n
             where t.track_key = n.track_key
               and (t.spotify_track_id is distinct from n.spotify_id or t.spotify_id_source is distinct from n.source)
            """
        )
    return stats


# ---------------------------------------------------------------------
# 3. Informe
# ---------------------------------------------------------------------

def _fmt(n) -> str:
    return f"{int(n):,}".replace(",", ".")


def _pct(n, total) -> str:
    return (f"{100 * n / total:.1f} %" if total else "—").replace(".", ",")


def _uri_id(uri: str) -> str:
    return uri.rsplit(":", 1)[-1]


# ID propuesto para cada pista: la URI más frecuente entre sus scrobbles
# emparejados (desempate: la escucha más reciente).
_PROPOSED_SQL = """
    create temp table tmp_track_uri on commit drop as
    with per_uri as (
        select f.track_key, s.spotify_track_uri, count(*) as n, max(f.played_at_utc) as last_played
          from v_history_match m
          join fact_scrobble f using (scrobble_id)
          join v_stream s using (stream_id)
         group by f.track_key, s.spotify_track_uri
    )
    select track_key, spotify_track_uri, n,
           row_number() over (partition by track_key order by n desc, last_played desc) as rk,
           count(*) over (partition by track_key) as n_uris
      from per_uri
"""


def write_history_report(conn: psycopg.Connection, path: Path) -> None:
    q1 = lambda sql, *p: conn.execute(sql, p).fetchone()[0]  # noqa: E731
    with conn.transaction():
        conn.execute(_PROPOSED_SQL)
        first_scrobble = q1("select min(played_at_utc) from fact_scrobble")
        total_streams = q1("select count(*) from fact_stream")
        rng = conn.execute("select min(ended_at_utc), max(ended_at_utc) from fact_stream").fetchone()
        eligible = q1("select count(*) from fact_stream where ms_played >= %s", MIN_MS)
        # Anteriores a Last.fm: empiezan antes del primer scrobble y no casan con
        # ninguno (una escucha que arranca 3 s antes del primer scrobble ES ese scrobble).
        pre = conn.execute(
            """
            select count(*), count(*) filter (where ms_played >= %s) from v_stream s
             where started_at_utc < %s
               and not exists (select 1 from history_match m where m.stream_id = s.stream_id)
            """,
            (MIN_MS, first_scrobble)).fetchone()
        scrobbles = q1("select count(*) from fact_scrobble")
        hist_window = q1("select count(*) from fact_scrobble where played_at_utc between %s and %s",
                         rng[0] - timedelta(minutes=10), rng[1])
        tiers = dict(conn.execute("select tier, count(*) from v_history_match group by 1").fetchall())
        matched = sum(tiers.values())

        tracks_total = q1("select count(*) from dim_track")
        track_plays_total = scrobbles
        with_id = conn.execute(
            """
            select count(*), coalesce(sum(tp.n), 0)
              from tmp_track_uri u
              join (select track_key, count(*) as n from fact_scrobble group by 1) tp using (track_key)
             where u.rk = 1
            """).fetchone()
        multi_uri = q1("select count(distinct track_key) from tmp_track_uri where n_uris > 1")
        search_done = q1("select count(*) from dim_track where spotify_id_source = 'search'")

        # Conflictos con las pistas emparejadas por búsqueda
        conflicts = conn.execute(
            """
            select t.track_key, a.name, t.name, t.spotify_track_id, u.spotify_track_uri,
                   h.track_name, h.artist_name, h.album_name, h.track_match, h.artist_match,
                   t.name_match, a.name_match
              from tmp_track_uri u
              join dim_track t using (track_key)
              join dim_artist a using (artist_key)
              join spotify_history_track h using (spotify_track_uri)
             where u.rk = 1 and t.spotify_id_source = 'search'
            """).fetchall()
        same_id = [c for c in conflicts if c[3] == _uri_id(c[4])]
        diff_id = [c for c in conflicts if c[3] != _uri_id(c[4])]
        same_song = [c for c in diff_id if c[8] == c[10] and c[9] == c[11]]
        other_song = [c for c in diff_id if not (c[8] == c[10] and c[9] == c[11])]

        aprox_sample = conn.execute(
            """
            select a.name, t.name, h.artist_name, h.track_name, m.diff_s
              from v_history_match m
              join fact_scrobble f using (scrobble_id)
              join dim_track t using (track_key)
              join dim_artist a on a.artist_key = f.artist_key
              join fact_stream s using (stream_id)
              join spotify_history_track h using (history_track_key)
             where m.tier = 'A_aprox'
             order by random() limit 20
            """).fetchall()

        # Nivel C: pistas sin emparejamiento por hora con título y artista
        # idénticos en el historial.
        level_c = conn.execute(
            """
            with unmatched as (
                select t.track_key, t.name, t.name_match, a.name as artist, a.name_match as artist_match,
                       (select count(*) from fact_scrobble f where f.track_key = t.track_key) as plays
                  from dim_track t join dim_artist a using (artist_key)
                 where not exists (select 1 from tmp_track_uri u where u.track_key = t.track_key)
            )
            select u.track_key, u.artist, u.name, u.plays,
                   (select h.spotify_track_uri from spotify_history_track h
                     where h.track_match = u.name_match and h.artist_match = u.artist_match
                     order by (select count(*) from fact_stream s where s.history_track_key = h.history_track_key) desc
                     limit 1) as uri
              from unmatched u
            """).fetchall()
        level_c = [r for r in level_c if r[4]]
        level_c_plays = sum(r[3] for r in level_c)
        long_unmatched = q1(
            "select count(*) from v_stream s where s.ms_played >= %s and s.started_at_utc >= %s "
            "and not exists (select 1 from history_match m where m.stream_id = s.stream_id)",
            MIN_MS, first_scrobble)

    def sample(rows, n=20):
        return rows[:n]

    lines = [
        "# Historial ampliado de Spotify: carga y cruce con Last.fm",
        "",
        "Generado por `python -m sona_ingest report-history`. **Nada de esto se ha aplicado todavía a `dim_track`.**",
        "",
        "## Carga",
        "",
        f"- Escuchas de pistas en `fact_stream`: **{_fmt(total_streams)}** "
        f"(del {rng[0]:%d/%m/%Y} al {rng[1]:%d/%m/%Y}).",
        f"- De ellas, de 30 s o más (las que Last.fm podría haber contado): {_fmt(eligible)}.",
        f"- **Anteriores al primer scrobble de Last.fm** ({first_scrobble:%d/%m/%Y %H:%M} UTC): "
        f"**{_fmt(pre[0])}** escuchas, {_fmt(pre[1])} de ellas de 30 s o más. "
        "Se quedan en `fact_stream` y no entran en las estadísticas.",
        "",
        "## Cruce escucha ↔ scrobble",
        "",
        f"Scrobbles en el periodo del historial: {_fmt(hist_window)}. Emparejados: **{_fmt(matched)}** "
        f"({_pct(matched, hist_window)}); sobre el total de {_fmt(scrobbles)} scrobbles: {_pct(matched, scrobbles)}.",
        "",
        "| Nivel | Regla | Scrobbles | % |",
        "|---|---|---:|---:|",
        f"| A | ±{TIER_A_S} s, título y artista iguales | {_fmt(tiers.get('A', 0))} | {_pct(tiers.get('A', 0), hist_window)} |",
        f"| A aprox. | ±{TIER_A_S} s, título **o** artista iguales, o similitud ≥ {SIMILARITY_MIN} | "
        f"{_fmt(tiers.get('A_aprox', 0))} | {_pct(tiers.get('A_aprox', 0), hist_window)} |",
        f"| B | {TIER_A_S} s – {TIER_B_S // 60} min, título y artista iguales | {_fmt(tiers.get('B', 0))} | "
        f"{_pct(tiers.get('B', 0), hist_window)} |",
        "",
        f"Escuchas de 30 s o más, posteriores al primer scrobble, que no casan con ningún scrobble: "
        f"{_fmt(long_unmatched)} (escuchas que Last.fm no registró: sin conexión, scrobbling caído, "
        "o que no cumplían la regla de la mitad / 4 min).",
        "",
        "## Pistas con ID de Spotify gracias al historial",
        "",
        f"- Pistas con un ID propuesto: **{_fmt(with_id[0])}** de {_fmt(tracks_total)} ({_pct(with_id[0], tracks_total)}), "
        f"que suman **{_pct(with_id[1], track_plays_total)} de tus escuchas**.",
        f"- Pistas con más de una URI en sus escuchas (ediciones, remasters, reediciones regionales): "
        f"{_fmt(multi_uri)}. Se propone la más frecuente.",
        f"- Ya emparejadas por búsqueda: {_fmt(search_done)}. De ellas, {_fmt(len(conflicts))} tienen ID en el historial: "
        f"{_fmt(len(same_id))} coinciden, **{_fmt(len(diff_id))} difieren** (gana el historial).",
        "",
        f"### Conflictos: misma canción, otra edición ({_fmt(len(same_song))})",
        "",
        "Mismo título y artista (normalizados) que en Last.fm; Spotify los tiene en otro álbum o remaster.",
        "",
        "| Artista | Pista (Last.fm) | ID por búsqueda | ID del historial | Álbum en el historial |",
        "|---|---|---|---|---|",
    ]
    for c in sample(same_song):
        lines.append(f"| {c[1]} | {c[2]} | `{c[3]}` | `{_uri_id(c[4])}` | {c[7] or '—'} |")
    lines += [
        "",
        f"### Conflictos: canción distinta ({_fmt(len(other_song))})",
        "",
        "El título o el artista del historial no coinciden con Last.fm (suelen ser emparejamientos «A aprox.»).",
        "",
        "| Artista (Last.fm) | Pista (Last.fm) | Artista (historial) | Pista (historial) | ID por búsqueda | ID del historial |",
        "|---|---|---|---|---|---|",
    ]
    for c in sample(other_song):
        lines.append(f"| {c[1]} | {c[2]} | {c[6]} | {c[5]} | `{c[3]}` | `{_uri_id(c[4])}` |")
    lines += [
        "",
        f"## Muestra de emparejados solo por hora + similitud (nivel A aprox., {_fmt(tiers.get('A_aprox', 0))} en total)",
        "",
        "| Artista (Last.fm) | Pista (Last.fm) | Artista (historial) | Pista (historial) | Dif. (s) |",
        "|---|---|---|---|---:|",
    ]
    for a, t, ha, ht, d in aprox_sample:
        lines.append(f"| {a} | {t} | {ha} | {ht} | {float(d):+.0f} |")
    lines += [
        "",
        f"## Nivel C (solo informativo, no se aplica sin tu OK): {_fmt(len(level_c))} pistas",
        "",
        f"Pistas sin emparejamiento por hora cuyo título y artista normalizados aparecen idénticos en el historial. "
        f"Suman {_fmt(level_c_plays)} escuchas ({_pct(level_c_plays, track_plays_total)}).",
        "",
        "| Artista | Pista | Escuchas | ID del historial |",
        "|---|---|---:|---|",
    ]
    for _k, artist, name, plays, uri in sorted(level_c, key=lambda r: -r[3])[:20]:
        lines.append(f"| {artist} | {name} | {plays} | `{_uri_id(uri)}` |")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
