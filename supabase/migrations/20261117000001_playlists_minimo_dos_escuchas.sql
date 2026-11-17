-- =====================================================================
-- Sona · Migración · Obsesiones mensuales: mínimo 2 escuchas
-- =====================================================================
-- Decisión del 17/11/2026: en la playlist de un mes solo entran canciones que
-- hayan sonado al menos 2 veces ese mes. Si no llegan a 30, la playlist se
-- queda con las que haya (sin rellenar con canciones de 1 escucha).
-- * Afecta a la selección calculada (mes en curso y meses sin congelar).
-- * Se aplica también a los meses YA congelados (OK de la propietaria): se
--   quitan de la selección congelada las canciones con menos de 2 escuchas.
--   Con los datos del 17/11/2026 solo cambia agosto de 2017 (30 → 7) y no
--   tenía playlist en Spotify. Spotify no se toca: una playlist ya creada solo
--   cambia cuando la propietaria pulsa «Guardar cambios».
-- * Las playlists de tus eras no cambian (50 canciones, sin mínimo).
-- =====================================================================

-- Mínimo de escuchas en el mes para entrar en la playlist mensual
create or replace function analytics.monthly_min_plays()
returns int
language sql immutable as $$ select 2 $$;
revoke execute on function analytics.monthly_min_plays() from public;

-- Selección de un mes, calculada ahora: hasta 30 canciones con al menos 2 escuchas
create or replace function analytics.monthly_selection(p_month date)
returns table (rank int, track_key bigint, plays int, minutes numeric, last_played timestamptz)
language sql stable as $$
    select (row_number() over (order by sum(plays) desc, coalesce(sum(minutes), 0) desc, max(last_played) desc,
                                     track_key))::int,
           track_key, sum(plays)::int, round(coalesce(sum(minutes), 0), 2), max(last_played)
      from analytics.mv_daily_track
     where local_date >= p_month and local_date < (p_month + interval '1 month')::date
     group by track_key
    having sum(plays) >= analytics.monthly_min_plays()   -- 17/11/2026: fuera las de 1 escucha
     order by 1
     limit 30
$$;

-- ---------------------------------------------------------------------
-- Meses ya congelados: misma regla
-- ---------------------------------------------------------------------
-- La selección está ordenada por escuchas, así que las canciones que salen son
-- siempre las últimas: los puestos que quedan siguen siendo 1, 2, 3… sin huecos.
delete from public.monthly_obsession where plays < analytics.monthly_min_plays();

-- Recuento de canciones y empate del puesto 30. Si el mes ya no llega a 30 no
-- hay corte ni empate que explicar.
update public.monthly_obsession_month f
   set tracks     = n.tracks,
       cut_plays  = case when n.tracks >= 30 then f.cut_plays end,
       tied_total = case when n.tracks >= 30 then f.tied_total end,
       tied_in    = case when n.tracks >= 30 then f.tied_in end
  from (select f2.month, (select count(*) from public.monthly_obsession o where o.month = f2.month)::smallint as tracks
          from public.monthly_obsession_month f2) n
 where n.month = f.month and n.tracks <> f.tracks;

-- Un mes congelado que se queda sin canciones deja de estar congelado, igual que
-- freeze_monthly_obsessions no congela los meses vacíos (con los datos actuales
-- no ocurre).
delete from public.monthly_obsession_month f
 where f.tracks = 0
   and not exists (select 1 from public.monthly_obsession o where o.month = f.month);
