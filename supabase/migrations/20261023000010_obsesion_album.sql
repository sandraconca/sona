-- =====================================================================
-- Sona · Migración 0013 · Obsesión con el nombre del álbum
-- =====================================================================
-- La web muestra «Artista · Álbum» bajo la canción de la Obsesión.
-- analytics.obsession devuelve una columna más, album_name: el álbum en el
-- que más veces ha sonado la canción. Solo cambia la función (no hay datos
-- que migrar); public.api_obsession la llama por nombre y no cambia.
-- =====================================================================

drop function analytics.obsession(date, int);

create function analytics.obsession(p_anchor date default ((now() at time zone 'Europe/Madrid')::date),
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
           -- Álbum: aquel en el que más has escuchado la canción (nombre unificado de mv_album_info)
           (select bi.name
              from fact_scrobble f
              join dim_album al using (album_key)
              join analytics.mv_album_info bi on bi.album_group = al.album_group
             where f.track_key = r.track_key
             group by bi.album_group, bi.name
             order by count(*) desc, bi.album_group
             limit 1),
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

revoke execute on all functions in schema analytics from public;
