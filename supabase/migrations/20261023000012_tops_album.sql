-- =====================================================================
-- Sona · Migración 0015 · Álbum de cada canción en los tops
-- =====================================================================
-- La pantalla Tops muestra «Artista · Álbum» bajo cada canción.
-- * mv_track_info guarda album_name: el álbum en el que más ha sonado la
--   canción (nombre unificado de mv_album_info).
-- * analytics.top devuelve album_name (solo en canciones; nulo en el resto).
-- * analytics.obsession lo toma de mv_track_info en vez de calcularlo.
-- Solo vistas materializadas (derivadas) y funciones: no toca datos.
-- public.api_top y public.api_obsession no cambian (devuelven la fila en JSON).
-- =====================================================================

drop function analytics.obsession(date, int);
drop function analytics.top(text, text, date, int, int, timestamptz);
drop materialized view analytics.mv_track_info;

create materialized view analytics.mv_track_info as
with per_album as (
    select f.track_key, al.album_group, al.cover_url, al.cover_url_md, al.cover_url_sm, count(*) as n
      from fact_scrobble f join dim_album al using (album_key)
     group by 1, 2, 3, 4, 5
),
-- Portada: la del álbum con portada en el que más ha sonado
best_cover as (
    select distinct on (track_key) track_key, cover_url, cover_url_md, cover_url_sm
      from per_album where cover_url is not null
     order by track_key, n desc
),
-- Álbum: el grupo de ediciones en el que más ha sonado
best_group as (
    select distinct on (track_key) track_key, album_group
      from (select track_key, album_group, sum(n) as n from per_album
             where album_group is not null group by 1, 2) x
     order by track_key, n desc, album_group
)
select t.track_key, t.name, a.name as artist_name, t.artist_key,
       c.cover_url, coalesce(c.cover_url_md, c.cover_url) as cover_md,
       coalesce(c.cover_url_sm, c.cover_url_md, c.cover_url) as cover_sm,
       bi.name as album_name
  from dim_track t join dim_artist a using (artist_key)
  left join best_cover c using (track_key)
  left join best_group g using (track_key)
  left join analytics.mv_album_info bi on bi.album_group = g.album_group;
create unique index on analytics.mv_track_info (track_key);

create function analytics.top(p_entity text, p_period text, p_anchor date, p_limit int default 10,
                              p_offset int default 0, p_now timestamptz default now())
returns table (rank int, key text, name text, subtitle text, album_name text, image_url text, image_md text, image_sm text, macro text,
               plays bigint, minutes numeric, last_played timestamptz, first_played timestamptz,
               prev_rank int, movement text, movement_n int, daily jsonb)
language plpgsql stable as $$
declare b record;
begin
    select * into b from analytics.period_bounds(p_period, p_anchor, p_now);
    return query
    with cur as (
        select * from analytics._ranked(p_entity, b.cur_from, b.cur_to) r
         where r.rank > p_offset and r.rank <= p_offset + p_limit
    ),
    prev as (
        select * from analytics._ranked(p_entity, b.prev_from, b.prev_to) r where r.rank <= 50
    ),
    daily_counts as (
        -- Escuchas por día (o por hora) SOLO de los elementos del top
        select x.k, x.i, count(*) as n
          from (
                select case p_entity when 'track' then s.track_key::text when 'artist' then s.artist_key::text
                                     else s.album_group end as k,
                       case when p_period = 'day' then s.local_hour::int else (s.local_date - b.first_day) end as i
                  from analytics.mv_scrobble s
                 where s.played_at_utc >= b.cur_from and s.played_at_utc < b.cur_to
               ) x
         where x.k in (select c2.key from cur c2)
         group by x.k, x.i
    )
    select c.rank, c.key,
           coalesce(ai.name, bi.name, ti.name),
           case p_entity when 'album' then bi.artist_name when 'track' then ti.artist_name else null end,
           case when p_entity = 'track' then ti.album_name end,
           coalesce(ai.image_url, bi.cover_url, ti.cover_url),
           coalesce(ai.image_md, bi.cover_md, ti.cover_md),
           coalesce(ai.image_sm, bi.cover_sm, ti.cover_sm),
           case p_entity when 'artist' then ai.macro
                         when 'track' then (select x.macro from analytics.mv_artist_info x where x.artist_key = ti.artist_key)
                         else null end,
           c.plays, round(c.minutes, 1), c.last_played, fp.first_played,
           p.rank,
           case when p.rank is null then 'new' when p.rank > c.rank then 'up'
                when p.rank < c.rank then 'down' else 'same' end,
           case when p.rank is null then null else abs(p.rank - c.rank) end,
           (select jsonb_agg(jsonb_build_object(
                       case when p_period = 'day' then 'hora' else 'fecha' end,
                       case when p_period = 'day' then bk.i::text else (b.first_day + bk.i)::text end,
                       'escuchas', coalesce(dc.n, 0))
                     order by bk.i)
              from generate_series(0, case when p_period = 'day' then 23 else b.last_day - b.first_day end) as bk(i)
              left join daily_counts dc on dc.k = c.key and dc.i = bk.i)
      from cur c
      left join prev p on p.key = c.key
      left join analytics.mv_first_play fp on fp.entity = p_entity and fp.key = c.key
      left join analytics.mv_artist_info ai on p_entity = 'artist' and ai.artist_key::text = c.key
      left join analytics.mv_album_info bi on p_entity = 'album' and bi.album_group = c.key
      left join analytics.mv_track_info ti on p_entity = 'track' and ti.track_key::text = c.key
     order by c.rank;
end $$;

create or replace function analytics.obsession(p_anchor date default ((now() at time zone 'Europe/Madrid')::date),
                                    p_limit int default 1)
returns table (rank int, track_key bigint, name text, artist_name text, album_name text, cover_url text, cover_md text,
               plays_7d bigint, weekly_avg numeric, excess numeric, ratio numeric,
               daily jsonb, max_streak int, max_streak_date date)
language sql stable as $$
    with w as (
        select t.track_key, sum(t.plays) filter (where t.local_date > p_anchor - 7)  as p7,
               coalesce(sum(t.plays) filter (where t.local_date <= p_anchor - 7), 0) as p90
          from analytics.mv_daily_track t
         where t.local_date between p_anchor - 96 and p_anchor
         group by t.track_key
    ),
    scored as (
        select w.track_key, w.p7, w.p90,
               w.p90 / (90 / 7.0)                       as weekly_avg,
               w.p7 - w.p90 / (90 / 7.0)                as excess,
               w.p7 / ((w.p90 + 1) / (90 / 7.0))        as ratio
          from w where w.p7 >= 5
    ),
    ranked as (
        select s.*, (row_number() over (order by s.excess desc, s.p7 desc, s.track_key))::int as rk
          from scored s where s.ratio >= 2
    ),
    runs as (
        -- Escuchas seguidas: tramos consecutivos (en el orden de todas tus
        -- escuchas) de la misma pista dentro de la ventana.
        select g.track_key, count(*)::int as n, min(g.local_date) as d
          from (
                select x.track_key, x.local_date,
                       sum(x.brk) over (order by x.played_at_utc, x.scrobble_id) as grp
                  from (
                        select s.track_key, s.local_date, s.played_at_utc, s.scrobble_id,
                               case when s.track_key = lag(s.track_key) over (order by s.played_at_utc, s.scrobble_id)
                                    then 0 else 1 end as brk
                          from analytics.mv_scrobble s
                         where s.local_date between p_anchor - 6 and p_anchor
                       ) x
               ) g
         group by g.track_key, g.grp
    )
    select r.rk, r.track_key, ti.name, ti.artist_name,
           ti.album_name,
           ti.cover_url, ti.cover_md,
           r.p7, round(r.weekly_avg, 2), round(r.excess, 2), round(r.ratio, 1),
           (select jsonb_agg(jsonb_build_object(
                       'fecha', d.date,
                       'escuchas', coalesce((select t.plays from analytics.mv_daily_track t
                                              where t.track_key = r.track_key and t.local_date = d.date), 0))
                     order by d.date)
              from analytics.dim_date d where d.date between p_anchor - 6 and p_anchor),
           mx.n, mx.d
      from ranked r
      join analytics.mv_track_info ti using (track_key)
      left join lateral (
            select ru.n, ru.d from runs ru where ru.track_key = r.track_key order by ru.n desc, ru.d desc limit 1
      ) mx on true
     where r.rk <= p_limit
     order by r.rk
$$;


revoke all on all tables in schema analytics from public;
revoke execute on all functions in schema analytics from public;
