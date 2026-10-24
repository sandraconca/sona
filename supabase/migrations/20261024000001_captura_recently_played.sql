-- =====================================================================
-- Sona · Migración 0016 · Captura diaria de Spotify (recently-played)
-- =====================================================================
-- Sustituye al historial ampliado a partir del 21/10/2026: en cada ejecución
-- del cron se piden las últimas escuchas a GET /me/player/recently-played
-- (máx. 50, desde el último cursor guardado).
--
-- * spotify_recent_play: una fila por escucha (pequeña: hora, ID de pista,
--   contexto desde el que sonó y nombres normalizados para emparejar).
--   scrobble_id / diff_s: el scrobble de Last.fm con el que se empareja.
-- * spotify_recent_run: una fila por llamada, para vigilar huecos: si llegan
--   las 50 completas, puede haber escuchas que ya no se ven.
-- * dim_track.spotify_id_source admite 'recently_played'.
-- Solo añade tablas vacías y amplía una lista de valores: no toca datos.
-- =====================================================================

create table spotify_recent_play (
    played_at_utc    timestamptz primary key,          -- lo que Spotify llama played_at
    spotify_track_id text        not null,
    duration_ms      integer,                          -- para calibrar si played_at es inicio o final
    track_match      text,                             -- título y artista normalizados (norm_match)
    artist_match     text,
    context_type     text,                             -- album | playlist | artist | collection… (nulo: sin contexto)
    context_uri      text,
    scrobble_id      bigint      references fact_scrobble (scrobble_id) on delete set null,
    diff_s           real,                             -- scrobble − inicio estimado, en segundos
    loaded_at        timestamptz not null default now()
);
comment on table spotify_recent_play is 'Escuchas capturadas de GET /me/player/recently-played, emparejadas con fact_scrobble.';
create unique index spotify_recent_play_scrobble_uq on spotify_recent_play (scrobble_id) where scrobble_id is not null;
alter table spotify_recent_play enable row level security;

create table spotify_recent_run (
    run_at       timestamptz primary key default now(),
    items        smallint    not null,                 -- escuchas devueltas (máx. 50)
    new_items    smallint    not null,                 -- de ellas, nuevas
    full_page    boolean     not null,                 -- llegaron las 50: posible hueco
    after_cursor timestamptz                           -- cursor usado (nulo en la primera)
);
comment on table spotify_recent_run is 'Una fila por llamada a recently-played (vigilancia de huecos).';
alter table spotify_recent_run enable row level security;

alter table dim_track drop constraint dim_track_spotify_id_source_check;
alter table dim_track add constraint dim_track_spotify_id_source_check
    check (spotify_id_source in ('search', 'history', 'history_name', 'manual', 'recently_played'));
