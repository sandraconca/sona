-- =====================================================================
-- Sona · Migración 0020 · Descubrir: orden y recuento de enganches
-- =====================================================================
-- analytics.discoveries admite ordenar por escuchas o por fecha (p_sort) y
-- devuelve cuántos de TODOS los descubrimientos del periodo te han
-- enganchado (escuchados en 3 días distintos o más), no solo de los que se
-- muestran. Solo cambia funciones.
-- =====================================================================

drop function public.api_discoveries(text, date);
drop function analytics.discoveries(text, date, timestamptz, int);

create function analytics.discoveries(p_period text, p_anchor date, p_sort text default 'plays',
                                      p_now timestamptz default now(), p_limit int default 24)
returns table (artist_key bigint, name text, image text, image_sm text, has_photo boolean, first_day date,
               first_song text, plays bigint, days bigint, arrival text, total bigint, hooked bigint)
language sql stable as $$
    with b as (select * from analytics.period_bounds(p_period, p_anchor, p_now)),
    disc as (
        select f.key::bigint as artist_key, f.first_played
          from analytics.mv_first_play f, b
         where f.entity = 'artist' and f.first_played >= greatest(b.cur_from, analytics.discovery_start())
           and f.first_played < b.cur_to
    ),
    stats as (
        -- escuchas y días distintos desde que lo descubriste hasta el final del periodo
        select d.artist_key, sum(x.plays) as plays, count(*) as days
          from disc d
          join analytics.mv_daily_artist x on x.artist_key = d.artist_key
         cross join b
         where x.local_date <= b.last_day
         group by d.artist_key
    ),
    firsts as (
        select distinct on (d.artist_key) d.artist_key, s.scrobble_id, s.track_key, s.local_date
          from disc d
          join analytics.mv_scrobble s on s.played_at_utc = d.first_played and s.artist_key = d.artist_key
         order by d.artist_key, s.scrobble_id
    )
    select d.artist_key, ai.name, ai.image_url, ai.image_sm, ai.has_photo, fs.local_date, t.name,
           st.plays, st.days, analytics.arrival_label(fs.scrobble_id), count(*) over (),
           count(*) filter (where st.days >= 3) over ()
      from disc d
      join stats st using (artist_key)
      join firsts fs using (artist_key)
      join analytics.mv_artist_info ai on ai.artist_key = d.artist_key
      join public.dim_track t on t.track_key = fs.track_key
     order by case when p_sort = 'recent' then extract(epoch from d.first_played) else st.plays end desc,
              d.first_played desc
     limit p_limit
$$;

create function public.api_discoveries(p_period text, p_anchor date, p_sort text) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select coalesce(jsonb_agg(to_jsonb(x)), '[]'::jsonb) from analytics.discoveries(p_period, p_anchor, p_sort) x);
end $$;

revoke execute on all functions in schema analytics from public;
revoke execute on function public.api_discoveries(text, date, text) from public;
do $$
begin
    if exists (select 1 from pg_roles where rolname = 'authenticated') then
        execute 'grant execute on function public.api_discoveries(text, date, text) to authenticated';
        execute 'revoke execute on function public.api_discoveries(text, date, text) from anon';
    end if;
end $$;
