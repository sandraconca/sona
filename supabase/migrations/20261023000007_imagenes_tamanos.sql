-- =====================================================================
-- Sona · Migración 0010 · Imágenes en tres tamaños
-- =====================================================================
-- Spotify da cada imagen en varias resoluciones, cada una con su URL:
-- portadas 640 / 300 / 64 px y artistas 640 / 320 / 160 px. Hasta ahora
-- solo se guardaba la mayor; desde aquí, las tres (la web pide la justa).
--   dim_artist: image_url (grande) + image_url_md + image_url_sm
--   dim_album:  cover_url (grande) + cover_url_md + cover_url_sm
-- Solo añade columnas que admiten nulos. Las ya enriquecidas se completan
-- con `python -m sona_ingest derive-image-sizes` (sin peticiones si el
-- patrón de URL se verifica; ver ingest/sona_ingest/images.py).
--
-- Las vistas de datos para mostrar y las funciones top / franjas /
-- obsession se recrean para devolver también los tamaños.
-- =====================================================================

alter table dim_artist add column image_url_md text, add column image_url_sm text;
alter table dim_album  add column cover_url_md text, add column cover_url_sm text;

drop materialized view analytics.mv_artist_info;
drop materialized view analytics.mv_album_info;
drop materialized view analytics.mv_track_info;
drop function analytics.top(text, text, date, int, int, timestamptz);
drop function analytics.franjas(date, date, text);
drop function analytics.obsession(date, int);

create materialized view analytics.mv_artist_info as
select a.artist_key, a.name, a.image_url, a.image_url_md as image_md, a.image_url_sm as image_sm,
       coalesce(m.macro, 'Sin género') as macro
  from dim_artist a left join artist_macro_genre m using (artist_key);
create unique index on analytics.mv_artist_info (artist_key);

create materialized view analytics.mv_album_info as
with per_album as (
    select al.album_group, al.album_key, al.name, al.cover_url, al.cover_url_md, al.cover_url_sm,
           al.artist_key, al.album_type,
           al.spotify_album_id, count(f.scrobble_id) as n
      from dim_album al left join fact_scrobble f using (album_key)
     where al.album_group is not null
     group by al.album_key
),
best_name as (
    select distinct on (album_group) album_group, name, artist_key, album_type
      from per_album order by album_group, n desc, album_key
),
best_cover as (
    select distinct on (album_group) album_group, cover_url, cover_url_md, cover_url_sm
      from per_album where cover_url is not null order by album_group, n desc, album_key
)
select b.album_group,
       b.name,
       case when b.album_group like 'sp:%' then 'Varios artistas' else a.name end as artist_name,
       c.cover_url,
       coalesce(c.cover_url_md, c.cover_url) as cover_md,
       coalesce(c.cover_url_sm, c.cover_url_md, c.cover_url) as cover_sm,
       b.album_group like 'sp:%'                                                  as is_compilation
  from best_name b
  left join best_cover c using (album_group)
  left join dim_artist a on a.artist_key = b.artist_key;
create unique index on analytics.mv_album_info (album_group);

create materialized view analytics.mv_track_info as
with per_album as (
    select f.track_key, al.cover_url, al.cover_url_md, al.cover_url_sm, count(*) as n
      from fact_scrobble f join dim_album al using (album_key)
     where al.cover_url is not null
     group by 1, 2, 3, 4
)
select t.track_key, t.name, a.name as artist_name, t.artist_key,
       c.cover_url, coalesce(c.cover_url_md, c.cover_url) as cover_md,
       coalesce(c.cover_url_sm, c.cover_url_md, c.cover_url) as cover_sm
  from dim_track t join dim_artist a using (artist_key)
  left join lateral (select p.cover_url, p.cover_url_md, p.cover_url_sm from per_album p
                     where p.track_key = t.track_key order by p.n desc limit 1) c on true;
create unique index on analytics.mv_track_info (track_key);

create function analytics.top(p_entity text, p_period text, p_anchor date, p_limit int default 10,
                              p_offset int default 0, p_now timestamptz default now())
returns table (rank int, key text, name text, subtitle text, image_url text, image_md text, image_sm text, macro text,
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

create function analytics.franjas(p_from date, p_to date, p_filter text default 'todos')
returns table (orden int, franja text, desde smallint, hasta smallint, plays bigint, pct numeric,
               artist_key bigint, artist_name text, artist_image text, artist_image_sm text, macro text)
language sql stable as $$
    with s as (
        select x.artist_key, x.played_at_utc,
               case when x.local_hour < 6 then 1 when x.local_hour < 14 then 2
                    when x.local_hour < 21 then 3 else 4 end as f
          from analytics.mv_scrobble x
          join analytics.dim_date d on d.date = x.local_date
         where x.local_date between p_from and p_to
           and (p_filter = 'todos' or (p_filter = 'laborables' and not d.is_weekend)
                or (p_filter = 'finde' and d.is_weekend))
    ),
    franjas(f, nombre, desde, hasta) as (
        values (1, 'madrugada', 0, 6), (2, 'mañana', 6, 14), (3, 'tarde', 14, 21), (4, 'noche', 21, 24)
    ),
    tot as (select f, count(*) as n from s group by f),
    top_artist as (
        select distinct on (f) f, artist_key
          from (select f, artist_key, count(*) as n, max(played_at_utc) as lp from s group by 1, 2) z
         order by f, n desc, lp desc
    ),
    top_macro as (
        select distinct on (f) f, macro
          from (select s.f, coalesce(m.macro, 'Sin género') as macro, count(*) as n
                  from s left join public.artist_macro_genre m using (artist_key) group by 1, 2) z
         order by f, n desc, macro
    )
    select fr.f, fr.nombre, fr.desde::smallint, fr.hasta::smallint, coalesce(t.n, 0),
           case when (select sum(n) from tot) > 0
                then round(100.0 * coalesce(t.n, 0) / (select sum(n) from tot), 1) else 0 end,
           ta.artist_key, ai.name, ai.image_url, ai.image_sm, tm.macro
      from franjas fr
      left join tot t on t.f = fr.f
      left join top_artist ta on ta.f = fr.f
      left join analytics.mv_artist_info ai on ai.artist_key = ta.artist_key
      left join top_macro tm on tm.f = fr.f
     order by fr.f
$$;

create function analytics.obsession(p_anchor date default ((now() at time zone 'Europe/Madrid')::date),
                                    p_limit int default 1)
returns table (rank int, track_key bigint, name text, artist_name text, cover_url text, cover_md text,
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
    select r.rk, r.track_key, ti.name, ti.artist_name, ti.cover_url, ti.cover_md,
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
