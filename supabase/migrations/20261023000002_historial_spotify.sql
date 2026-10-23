-- =====================================================================
-- Sona · Migración 0005 · Historial ampliado de Spotify
-- =====================================================================
-- fact_stream estaba VACÍA (comprobado antes de escribir esta migración):
-- se recrea con su estructura definitiva sin tocar datos.
-- El resto: tablas nuevas y una columna que admite nulos en dim_track.
--
-- Privacidad: del JSON exportado NO se guardan ip_addr, conn_country,
-- incognito_mode ni offline_timestamp; de platform solo la familia
-- (ios, android, windows…), no el modelo de dispositivo. Los podcasts y
-- audiolibros no se cargan.
--
-- Last.fm sigue siendo la fuente de verdad de las estadísticas: fact_stream
-- es complementaria (skips, minutos reales, plataforma, IDs de Spotify).
-- =====================================================================

drop table fact_stream;

-- Nombres de cada pista del historial (una fila por URI, en vez de repetir
-- los nombres en cada una de las ~466.000 escuchas).
create table spotify_history_track (
    spotify_track_uri  text primary key,            -- spotify:track:<id>
    track_name         text,
    artist_name        text,
    album_name         text,
    track_match        text,                        -- normalización agresiva (para el cruce)
    artist_match       text
);
create index spotify_history_track_match_idx on spotify_history_track (track_match, artist_match);

create table fact_stream (
    stream_id          bigint generated always as identity primary key,
    ended_at_utc       timestamptz not null,        -- "ts" del JSON: cuándo TERMINÓ la reproducción
    started_at_utc     timestamptz not null,        -- ts − ms_played (sin contar pausas)
    ms_played          integer     not null,
    spotify_track_uri  text        not null references spotify_history_track (spotify_track_uri),
    platform           text,                        -- familia: ios | android | windows | cast | partner | web | …
    shuffle            boolean,
    skipped            boolean,
    offline            boolean,
    reason_start       text,
    reason_end         text,
    loaded_at          timestamptz not null default now(),
    -- Carga idempotente. Los duplicados exactos del export se guardan una vez.
    constraint fact_stream_uq unique (ended_at_utc, spotify_track_uri)
);
create index fact_stream_started_idx on fact_stream (started_at_utc);
create index fact_stream_uri_idx     on fact_stream (spotify_track_uri);

-- Resultado del cruce escucha ↔ scrobble (1 a 1: una escucha no puede ir
-- con dos scrobbles ni al revés). Se recalcula entero con match-history.
create table history_match (
    stream_id     bigint      primary key references fact_stream (stream_id) on delete cascade,
    scrobble_id   bigint      not null unique references fact_scrobble (scrobble_id),
    tier          text        not null check (tier in ('A', 'A_aprox', 'B')),
    diff_s        numeric     not null,              -- played_at_utc (Last.fm) − started_at_utc
    matched_at    timestamptz not null default now()
);

-- De dónde sale el ID de Spotify de cada pista.
alter table dim_track
    add column spotify_id_source text check (spotify_id_source in ('search', 'history', 'manual'));
update dim_track set spotify_id_source = 'search' where spotify_track_id is not null;

alter table spotify_history_track enable row level security;
alter table fact_stream           enable row level security;
alter table history_match         enable row level security;
