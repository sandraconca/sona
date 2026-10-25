-- =====================================================================
-- Sona · Migración 0017 · Escuchas globales de Last.fm por artista
-- =====================================================================
-- Para «Joyas ocultas» (Descubrir): «tú eres el X % de sus escuchas» =
-- tus escuchas ÷ escuchas globales del artista en Last.fm (artist.getInfo,
-- stats.playcount). Se piden una vez por artista y se guardan (caché).
-- Solo añade columnas que admiten nulos: no toca datos.
-- =====================================================================

alter table dim_artist
    add column lastfm_playcount bigint,
    add column lastfm_stats_at  timestamptz;
comment on column dim_artist.lastfm_playcount is 'Escuchas globales del artista en Last.fm (artist.getInfo).';
