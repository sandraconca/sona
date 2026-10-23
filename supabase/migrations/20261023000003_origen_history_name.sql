-- =====================================================================
-- Sona · Migración 0006 · Nuevo origen de ID: 'history_name'
-- =====================================================================
-- Solo amplía la lista de valores permitidos de dim_track.spotify_id_source:
--   search        → búsqueda en Spotify
--   history       → historial ampliado, cruce por hora con un scrobble
--   history_name  → historial ampliado, mismo título y artista (nivel C)
--   manual        → ingest/correcciones.csv
-- =====================================================================

alter table dim_track drop constraint dim_track_spotify_id_source_check;
alter table dim_track add constraint dim_track_spotify_id_source_check
    check (spotify_id_source in ('search', 'history', 'history_name', 'manual'));
