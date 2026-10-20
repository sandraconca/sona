-- =====================================================================
-- Sona · Migración 0001 · Esquema inicial (Fase 1)
-- =====================================================================
-- Convenciones:
--   * Claves internas numéricas (*_key, bigint identity). Los IDs externos
--     (Spotify, MusicBrainz) van en columnas aparte y pueden estar vacíos.
--   * Timestamps siempre en UTC (timestamptz). La conversión a
--     Europe/Madrid se hará en las vistas analíticas (Fase 3).
--   * Tres versiones de cada nombre:
--       name       → tal como llega de Last.fm (es lo que se muestra)
--       name_norm  → normalización "segura" (mayúsculas, espacios, Unicode,
--                    comillas tipográficas). Define la IDENTIDAD de la
--                    entidad: es la clave natural única.
--       name_match → normalización agresiva (sin "feat.", "Remastered",
--                    "- Live", tildes ni signos). Solo para buscar en
--                    Spotify en la Fase 2; NO decide identidad.
--   * Álbumes: Last.fm no da el "artista del álbum", solo el de la pista.
--     Por eso un álbum se identifica por (artista de la pista, nombre) y
--     los recopilatorios con varios artistas quedan partidos en varios
--     álbumes. Se revisará en la Fase 2.
--   * RLS activado en todas las tablas y SIN políticas: nadie entra por la
--     API pública de Supabase. La ingesta conecta con la cadena de Postgres
--     como propietaria de las tablas, y RLS no le afecta. Las políticas de
--     lectura para la web llegarán en la Fase 4.
-- =====================================================================


-- ---------------------------------------------------------------------
-- Dimensiones
-- ---------------------------------------------------------------------

create table dim_artist (
    artist_key         bigint generated always as identity primary key,
    name               text        not null,
    name_norm          text        not null unique,
    name_match         text        not null,
    lastfm_mbid        text,                       -- MusicBrainz ID (a veces vacío)
    spotify_artist_id  text,                       -- Fase 2
    image_url          text,                       -- Fase 2 (Spotify)
    lastfm_listeners   bigint,                     -- Fase 2 (artist.getInfo)
    enrichment_status  text        not null default 'pending'
                       check (enrichment_status in ('pending', 'done', 'not_found', 'error')),
    created_at         timestamptz not null default now(),
    updated_at         timestamptz
);
comment on table dim_artist is 'Artistas. Identidad = name_norm (normalización segura del nombre de Last.fm).';

create table dim_album (
    album_key               bigint generated always as identity primary key,
    artist_key              bigint      not null references dim_artist (artist_key),
    name                    text        not null,
    name_norm               text        not null,
    name_match              text        not null,
    lastfm_mbid             text,
    spotify_album_id        text,                  -- Fase 2
    release_date            date,                  -- Fase 2
    release_date_precision  text check (release_date_precision in ('year', 'month', 'day')),
    cover_url               text,                  -- ya en Fase 1: viene en cada scrobble de Last.fm
    total_tracks            integer,               -- Fase 2
    enrichment_status       text        not null default 'pending'
                            check (enrichment_status in ('pending', 'done', 'not_found', 'error')),
    created_at              timestamptz not null default now(),
    updated_at              timestamptz,
    unique (artist_key, name_norm)
);
comment on table dim_album is 'Álbumes. Identidad = (artista de la pista, name_norm): los recopilatorios quedan partidos por artista (revisar en Fase 2).';

create table dim_track (
    track_key          bigint generated always as identity primary key,
    artist_key         bigint      not null references dim_artist (artist_key),
    name               text        not null,
    name_norm          text        not null,
    name_match         text        not null,
    lastfm_mbid        text,
    spotify_track_id   text,                       -- Fase 2
    duration_ms        integer,                    -- Fase 2 (base de los minutos estimados)
    explicit           boolean,                    -- Fase 2
    enrichment_status  text        not null default 'pending'
                       check (enrichment_status in ('pending', 'done', 'not_found', 'error')),
    created_at         timestamptz not null default now(),
    updated_at         timestamptz,
    unique (artist_key, name_norm)
);
comment on table dim_track is 'Pistas. Identidad = (artista, name_norm). Una pista no pertenece a un único álbum: el álbum va en cada scrobble.';

create table dim_genre (
    genre_key   bigint generated always as identity primary key,
    name        text        not null unique,       -- en minúsculas
    created_at  timestamptz not null default now()
);

create table bridge_artist_genre (
    artist_key  bigint   not null references dim_artist (artist_key),
    genre_key   bigint   not null references dim_genre (genre_key),
    source      text     not null check (source in ('spotify', 'lastfm')),
    weight      smallint,                          -- peso del tag de Last.fm (0–100); nulo en Spotify
    primary key (artist_key, genre_key, source)
);
create index bridge_artist_genre_genre_idx on bridge_artist_genre (genre_key);


-- ---------------------------------------------------------------------
-- Hechos
-- ---------------------------------------------------------------------

create table fact_scrobble (
    scrobble_id    bigint generated always as identity primary key,
    played_at_utc  timestamptz not null,
    track_key      bigint      not null references dim_track (track_key),
    artist_key     bigint      not null references dim_artist (artist_key),
    album_key      bigint      references dim_album (album_key),   -- nulo si Last.fm no trae álbum
    loaded_at      timestamptz not null default now(),
    -- Clave de la carga idempotente: el mismo segundo + la misma pista = el mismo scrobble.
    -- Como empieza por played_at_utc, este índice también sirve para filtrar por periodo.
    constraint fact_scrobble_uq unique (played_at_utc, track_key)
);
comment on table fact_scrobble is 'Una fila por scrobble de Last.fm (fuente de verdad del recuento de escuchas).';

-- Índices para "evolución de X en el tiempo" (artista, pista, álbum + fecha)
create index fact_scrobble_artist_idx on fact_scrobble (artist_key, played_at_utc);
create index fact_scrobble_track_idx  on fact_scrobble (track_key,  played_at_utc);
create index fact_scrobble_album_idx  on fact_scrobble (album_key,  played_at_utc);

-- Historial ampliado de Spotify (opcional, Fase 6). Se crea ya vacía para
-- tener el modelo completo; sus detalles se ajustarán en esa fase.
create table fact_stream (
    stream_id          bigint generated always as identity primary key,
    played_at_utc      timestamptz not null,
    track_key          bigint      references dim_track (track_key),
    spotify_track_uri  text,
    ms_played          integer     not null,
    skipped            boolean,
    shuffle            boolean,
    platform           text,
    reason_start       text,
    reason_end         text,
    loaded_at          timestamptz not null default now()
);
create index fact_stream_played_idx on fact_stream (played_at_utc);


-- ---------------------------------------------------------------------
-- Control de la ingesta
-- ---------------------------------------------------------------------

-- Registro de cada ejecución (útil para ver en SQL qué ha pasado y cuándo).
create table ingest_run (
    run_id              bigint generated always as identity primary key,
    kind                text        not null check (kind in ('backfill', 'incremental')),
    status              text        not null default 'running'
                        check (status in ('running', 'ok', 'error', 'interrupted')),
    started_at          timestamptz not null default now(),
    finished_at         timestamptz,
    range_from          timestamptz,
    range_to            timestamptz,
    scrobbles_read      integer     not null default 0,
    scrobbles_inserted  integer     not null default 0,
    error               text
);

-- Estado clave → valor. Aquí vive el punto de control del backfill.
create table ingest_state (
    key         text primary key,
    value       jsonb       not null,
    updated_at  timestamptz not null default now()
);


-- ---------------------------------------------------------------------
-- Seguridad: RLS en todas las tablas (sin políticas = acceso cerrado)
-- ---------------------------------------------------------------------

alter table dim_artist           enable row level security;
alter table dim_album            enable row level security;
alter table dim_track            enable row level security;
alter table dim_genre            enable row level security;
alter table bridge_artist_genre  enable row level security;
alter table fact_scrobble        enable row level security;
alter table fact_stream          enable row level security;
alter table ingest_run           enable row level security;
alter table ingest_state         enable row level security;
