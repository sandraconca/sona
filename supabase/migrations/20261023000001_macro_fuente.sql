-- =====================================================================
-- Sona · Migración 0004 · Fuente del macrogénero principal
-- =====================================================================
-- Añade una columna que admite nulos a una tabla DERIVADA (se recalcula
-- entera con rebuild-genres): no hay datos originales en juego.
--   manual  → ingest/artistas_macro.csv
--   lastfm  → tags de Last.fm
--   spotify → géneros de Spotify (artista sin tags de Last.fm)
--   null    → "Sin género"
-- =====================================================================

alter table artist_macro_genre
    add column source text check (source in ('manual', 'lastfm', 'spotify'));
