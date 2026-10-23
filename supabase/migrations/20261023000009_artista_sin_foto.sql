-- =====================================================================
-- Sona · Migración 0012 · Artistas sin foto → portada de su álbum más escuchado
-- =====================================================================
-- Mientras el enriquecimiento con Spotify no trae la foto de un artista,
-- la web mostraba solo su inicial. Ahora mv_artist_info rellena las tres
-- columnas de imagen con la portada de SU álbum más escuchado (con portada).
-- La columna nueva has_photo dice si la imagen es una foto real del artista.
--
-- Solo cambia una vista materializada (datos derivados, se reconstruye de
-- las tablas): no toca ningún dato. Las funciones que la leen (top,
-- franjas, top_insights…) no cambian: la consultan por nombre.
-- =====================================================================

drop materialized view analytics.mv_artist_info;

create materialized view analytics.mv_artist_info as
with best_cover as (
    -- Por artista, el álbum con portada que más veces ha sonado
    select distinct on (f.artist_key)
           f.artist_key, al.cover_url, al.cover_url_md, al.cover_url_sm
      from (select artist_key, album_key, count(*) as n
              from fact_scrobble where album_key is not null
             group by 1, 2) f
      join dim_album al using (album_key)
     where al.cover_url is not null
     order by f.artist_key, f.n desc, f.album_key
)
select a.artist_key, a.name,
       coalesce(a.image_url, c.cover_url)                                          as image_url,
       coalesce(a.image_url_md, a.image_url, c.cover_url_md, c.cover_url)          as image_md,
       coalesce(a.image_url_sm, a.image_url_md, a.image_url,
                c.cover_url_sm, c.cover_url_md, c.cover_url)                       as image_sm,
       a.image_url is not null                                                     as has_photo,
       coalesce(m.macro, 'Sin género') as macro
  from dim_artist a
  left join artist_macro_genre m using (artist_key)
  left join best_cover c using (artist_key);
create unique index on analytics.mv_artist_info (artist_key);

revoke all on all tables in schema analytics from public;
