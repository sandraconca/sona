-- =====================================================================
-- Sona · Migración 0002 · Enriquecimiento (Fase 2)
-- =====================================================================
-- Solo AÑADE tablas y columnas que admiten nulos: no modifica ni borra
-- nada de lo cargado en la Fase 1.
-- =====================================================================


-- ---------------------------------------------------------------------
-- Cola de enriquecimiento (y caché: lo que está 'done' no se vuelve a pedir)
-- ---------------------------------------------------------------------
-- Una fila por entidad y fuente. La prioridad NO se guarda: se calcula al
-- elegir el lote (por nº de escuchas), así siempre refleja lo actual.
create table enrichment_task (
    entity_type      text        not null check (entity_type in ('track', 'artist')),
    entity_key       bigint      not null,
    source           text        not null check (source in ('spotify', 'lastfm')),
    status           text        not null default 'pending'
                     check (status in ('pending', 'done', 'not_found', 'error', 'skipped')),
    attempts         smallint    not null default 0,
    next_attempt_at  timestamptz,                 -- para reintentar los 'error' más tarde
    last_error       text,
    created_at       timestamptz not null default now(),
    updated_at       timestamptz,
    primary key (entity_type, entity_key, source)
);
comment on table enrichment_task is 'Cola/estado de enriquecimiento por entidad y fuente. done = ya en caché, no se vuelve a pedir.';
create index enrichment_task_pending_idx on enrichment_task (source, entity_type, status);


-- ---------------------------------------------------------------------
-- Correcciones manuales del emparejamiento con Spotify
-- ---------------------------------------------------------------------
-- Para una pista o artista concreto (busca su *_key con SQL):
--   * spotify_id = '…'  → se usa ese ID en vez de buscar
--   * skip = true       → no se busca en Spotify
-- Tras añadir una corrección, pon su tarea en 'pending' para que se
-- vuelva a procesar:
--   update enrichment_task set status = 'pending', attempts = 0
--    where entity_type = 'track' and entity_key = 123 and source = 'spotify';
create table name_correction (
    entity_type  text        not null check (entity_type in ('track', 'artist')),
    entity_key   bigint      not null,
    spotify_id   text,
    skip         boolean     not null default false,
    note         text,
    created_at   timestamptz not null default now(),
    primary key (entity_type, entity_key),
    check (spotify_id is not null or skip)
);


-- ---------------------------------------------------------------------
-- Refresh token de Spotify vigente
-- ---------------------------------------------------------------------
-- Si al renovar el access token Spotify devuelve un refresh token nuevo,
-- se guarda aquí y se usa a partir de entonces. El secret de GitHub /
-- el .env son solo el valor inicial. RLS sin políticas: nadie lo lee
-- desde la API pública.
create table spotify_token (
    id             smallint    primary key default 1 check (id = 1),   -- una sola fila
    refresh_token  text        not null,
    updated_at     timestamptz not null default now()
);


-- ---------------------------------------------------------------------
-- Tags de Last.fm en bruto (peso ≥ 10)
-- ---------------------------------------------------------------------
-- Se guardan todos los que superan el umbral, ANTES de aplicar la lista de
-- exclusión. Así, si cambias la lista (ingest/tags_excluidos.txt), los
-- géneros se recalculan sin volver a llamar a Last.fm.
create table lastfm_artist_tag (
    artist_key  bigint   not null references dim_artist (artist_key),
    tag         text     not null,              -- normalizado (minúsculas, espacios)
    weight      smallint not null,              -- 0–100 según Last.fm
    primary key (artist_key, tag)
);
create index lastfm_artist_tag_tag_idx on lastfm_artist_tag (tag);


-- ---------------------------------------------------------------------
-- Columnas nuevas en dimensiones
-- ---------------------------------------------------------------------
-- Álbum según Spotify: tipo y artista del álbum. Sirven para reunir en la
-- Fase 3 los recopilatorios que Last.fm parte por artista (mismo
-- spotify_album_id → un solo álbum, "Varios artistas").
alter table dim_album add column album_type        text check (album_type in ('album', 'single', 'compilation'));
alter table dim_album add column album_artist_name text;

create index dim_album_spotify_idx  on dim_album  (spotify_album_id)  where spotify_album_id is not null;
create index dim_artist_spotify_idx on dim_artist (spotify_artist_id) where spotify_artist_id is not null;
create index dim_track_artist_idx   on dim_track  (artist_key);


-- ---------------------------------------------------------------------
-- RLS
-- ---------------------------------------------------------------------
alter table enrichment_task    enable row level security;
alter table name_correction    enable row level security;
alter table spotify_token      enable row level security;
alter table lastfm_artist_tag  enable row level security;
