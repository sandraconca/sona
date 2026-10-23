-- =====================================================================
-- Sona · Migración 0007 · Capa analítica (Fase 3)
-- =====================================================================
-- Todo vive en el esquema `analytics`, que la API pública de Supabase NO
-- expone: las vistas materializadas no admiten RLS, así que en `public`
-- serían legibles con la publishable key. En la Fase 4 la web accederá
-- mediante funciones que comprueban el usuario.
--
-- Definiciones (docs/proyecto.md, Fase 3):
--   * Calendario en Europe/Madrid; semana de lunes a domingo.
--   * Escucha = scrobble de Last.fm (fact_scrobble). fact_stream no cuenta.
--   * Minutos = duración de Spotify → mediana del artista → mediana global
--     (se marca qué parte es estimada). ms_played no se usa.
--   * Comparativa justa: periodo en curso frente al mismo tramo transcurrido
--     del anterior; periodos cerrados, completos.
--
-- Rendimiento: vistas materializadas con agregados diarios que se refrescan
-- al final de cada ingesta (python -m sona_ingest refresh-analytics). Las
-- funciones leen de ahí; solo el tramo final de un periodo en curso (el día
-- de hoy hasta la hora actual) se lee escucha a escucha de mv_scrobble.
--
-- Cambio en una tabla con datos: dim_album gana la columna album_group
-- (admite nulos, se calcula en Python y se puede recalcular entera).
-- =====================================================================

create schema analytics;
revoke all on schema analytics from public;
alter default privileges in schema analytics revoke execute on functions from public;

-- ---------------------------------------------------------------------
-- Agrupación de álbumes: ediciones del mismo disco juntas
-- ---------------------------------------------------------------------
--   * recopilatorio con ID de Spotify → 'sp:<spotify_album_id>' ("Varios artistas")
--   * resto → 'a<artist_key>:<nombre sin sufijos de edición>'
-- La calcula ingest/sona_ingest/analytics.py (misma normalización que el resto).
alter table dim_album add column album_group text;
create index dim_album_group_idx on dim_album (album_group);

-- ---------------------------------------------------------------------
-- Calendario
-- ---------------------------------------------------------------------
create table analytics.dim_date as
select d::date                                   as date,
       extract(isodow from d)::smallint           as dow,          -- 1 = lunes … 7 = domingo
       date_trunc('week', d)::date                as week_start,   -- lunes
       date_trunc('month', d)::date               as month_start,
       date_trunc('year', d)::date                as year_start,
       extract(isodow from d) in (6, 7)           as is_weekend
  from generate_series(date '2015-01-01', date '2035-12-31', interval '1 day') as d;
alter table analytics.dim_date add primary key (date);
alter table analytics.dim_date enable row level security;

-- Medianoche local de una fecha, como instante (respeta el cambio de hora).
create function analytics.local_midnight(d date) returns timestamptz
language sql stable as $$ select (d::timestamp at time zone 'Europe/Madrid') $$;

-- ---------------------------------------------------------------------
-- Minutos por pista
-- ---------------------------------------------------------------------
create materialized view analytics.mv_track_minutes as
with known as (
    select track_key, artist_key, duration_ms from dim_track where duration_ms > 0
),
artist_median as (
    select artist_key, percentile_cont(0.5) within group (order by duration_ms) as ms from known group by 1
),
global_median as (
    select percentile_cont(0.5) within group (order by duration_ms) as ms from known
)
select t.track_key,
       round((coalesce(nullif(t.duration_ms, 0), am.ms, g.ms, 210000) / 60000.0)::numeric, 4) as minutes,  -- numeric: percentile_cont da double
       case when t.duration_ms > 0 then 'spotify'
            when am.ms is not null then 'artist_median'
            when g.ms is not null then 'global_median'
            else 'default' end                                           as duration_source
  from dim_track t
  left join artist_median am using (artist_key)
  cross join global_median g;
create unique index on analytics.mv_track_minutes (track_key);

-- ---------------------------------------------------------------------
-- Escuchas en hora local (base de todo lo demás)
-- ---------------------------------------------------------------------
create materialized view analytics.mv_scrobble as
select f.scrobble_id,
       f.played_at_utc,
       (f.played_at_utc at time zone 'Europe/Madrid')::date                      as local_date,
       extract(hour from f.played_at_utc at time zone 'Europe/Madrid')::smallint as local_hour,
       f.track_key,
       f.artist_key,
       al.album_group,                                                            -- nulo si no hay álbum
       m.minutes,
       m.duration_source <> 'spotify'                                             as minutes_est
  from fact_scrobble f
  join analytics.mv_track_minutes m using (track_key)
  left join dim_album al using (album_key);
create unique index on analytics.mv_scrobble (scrobble_id);
create index on analytics.mv_scrobble (played_at_utc);
create index on analytics.mv_scrobble (local_date);

-- ---------------------------------------------------------------------
-- Agregados diarios
-- ---------------------------------------------------------------------
create materialized view analytics.mv_daily_track as
select local_date, track_key,
       count(*)::bigint                                          as plays,
       sum(minutes)                                              as minutes,
       coalesce(sum(minutes) filter (where minutes_est), 0)      as minutes_est,
       max(played_at_utc)                                        as last_played
  from analytics.mv_scrobble group by 1, 2;
create unique index on analytics.mv_daily_track (local_date, track_key);
create index on analytics.mv_daily_track (track_key, local_date);

create materialized view analytics.mv_daily_artist as
select local_date, artist_key,
       count(*)::bigint as plays, sum(minutes) as minutes,
       coalesce(sum(minutes) filter (where minutes_est), 0) as minutes_est,
       max(played_at_utc) as last_played
  from analytics.mv_scrobble group by 1, 2;
create unique index on analytics.mv_daily_artist (local_date, artist_key);
create index on analytics.mv_daily_artist (artist_key, local_date);

create materialized view analytics.mv_daily_album as
select local_date, album_group,
       count(*)::bigint as plays, sum(minutes) as minutes,
       coalesce(sum(minutes) filter (where minutes_est), 0) as minutes_est,
       max(played_at_utc) as last_played
  from analytics.mv_scrobble where album_group is not null group by 1, 2;
create unique index on analytics.mv_daily_album (local_date, album_group);
create index on analytics.mv_daily_album (album_group, local_date);

create materialized view analytics.mv_daily_hour as
select local_date, local_hour, count(*)::bigint as plays, sum(minutes) as minutes
  from analytics.mv_scrobble group by 1, 2;
create unique index on analytics.mv_daily_hour (local_date, local_hour);

-- Primera escucha histórica (descubrimientos y "Primera escucha" en Tops)
create materialized view analytics.mv_first_play as
select 'track'::text as entity, track_key::text as key, min(played_at_utc) as first_played
  from analytics.mv_scrobble group by 2
union all
select 'artist', artist_key::text, min(played_at_utc) from analytics.mv_scrobble group by 2
union all
select 'album', album_group, min(played_at_utc) from analytics.mv_scrobble where album_group is not null group by 2;
create unique index on analytics.mv_first_play (entity, key);
create index on analytics.mv_first_play (entity, first_played);

-- Escuchas por macrogénero (cada escucha en el macro principal de su artista)
create materialized view analytics.mv_daily_macro as
select s.local_date, coalesce(m.macro, 'Sin género') as macro, count(*)::bigint as plays
  from analytics.mv_scrobble s
  left join artist_macro_genre m using (artist_key)
 group by 1, 2;
create unique index on analytics.mv_daily_macro (local_date, macro);

-- ---------------------------------------------------------------------
-- Datos para mostrar (nombre, imagen…)
-- ---------------------------------------------------------------------
create materialized view analytics.mv_artist_info as
select a.artist_key, a.name, a.image_url, coalesce(m.macro, 'Sin género') as macro
  from dim_artist a left join artist_macro_genre m using (artist_key);
create unique index on analytics.mv_artist_info (artist_key);

-- Álbum (grupo): nombre y portada del álbum más escuchado del grupo.
create materialized view analytics.mv_album_info as
with per_album as (
    select al.album_group, al.album_key, al.name, al.cover_url, al.artist_key, al.album_type,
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
    select distinct on (album_group) album_group, cover_url
      from per_album where cover_url is not null order by album_group, n desc, album_key
)
select b.album_group,
       b.name,
       case when b.album_group like 'sp:%' then 'Varios artistas' else a.name end as artist_name,
       c.cover_url,
       b.album_group like 'sp:%'                                                  as is_compilation
  from best_name b
  left join best_cover c using (album_group)
  left join dim_artist a on a.artist_key = b.artist_key;
create unique index on analytics.mv_album_info (album_group);

-- Pista: portada del álbum con el que más la escuchas.
create materialized view analytics.mv_track_info as
with per_album as (
    select f.track_key, al.cover_url, count(*) as n
      from fact_scrobble f join dim_album al using (album_key)
     where al.cover_url is not null
     group by 1, 2
)
select t.track_key, t.name, a.name as artist_name, t.artist_key,
       (select p.cover_url from per_album p where p.track_key = t.track_key order by p.n desc limit 1) as cover_url
  from dim_track t join dim_artist a using (artist_key);
create unique index on analytics.mv_track_info (track_key);


-- =====================================================================
-- Funciones
-- =====================================================================

-- ---------------------------------------------------------------------
-- Límites de un periodo y de su periodo anterior equivalente
-- ---------------------------------------------------------------------
-- p_period: day | week | month | year. p_anchor: cualquier fecha del periodo.
-- En curso: actual = [inicio, ahora) y anterior = [inicio − 1 periodo, ahora − 1 periodo).
--   "− 1 periodo" con aritmética de calendario: el 31 de marzo menos un mes
--   es el 28/29 de febrero y el 29 de febrero menos un año, el 28.
-- Cerrado: ambos completos.
create function analytics.period_bounds(p_period text, p_anchor date, p_now timestamptz default now())
returns table (cur_from timestamptz, cur_to timestamptz, prev_from timestamptz, prev_to timestamptz,
               is_current boolean, first_day date, last_day date)
language plpgsql stable as $$
declare
    unit  interval;
    s     date;
    e     date;
    now_l timestamp := p_now at time zone 'Europe/Madrid';
begin
    unit := case p_period when 'day' then interval '1 day' when 'week' then interval '1 week'
                          when 'month' then interval '1 month' when 'year' then interval '1 year' end;
    if unit is null then
        raise exception 'Periodo no válido: % (usa day, week, month o year)', p_period;
    end if;
    s := case p_period when 'day' then p_anchor
                       when 'week' then date_trunc('week', p_anchor)::date
                       when 'month' then date_trunc('month', p_anchor)::date
                       else date_trunc('year', p_anchor)::date end;
    e := (s + unit)::date;                                  -- exclusivo
    is_current := now_l >= s and now_l < e;
    cur_from  := analytics.local_midnight(s);
    prev_from := ((s - unit)::date)::timestamp at time zone 'Europe/Madrid';
    if is_current then
        cur_to  := p_now;
        prev_to := (now_l - unit) at time zone 'Europe/Madrid';
        last_day := now_l::date;
    else
        cur_to  := analytics.local_midnight(e);
        prev_to := cur_from;
        last_day := e - 1;
    end if;
    first_day := s;
    return next;
end $$;

-- ---------------------------------------------------------------------
-- Agregado por entidad en un intervalo [p_from, p_to)
-- ---------------------------------------------------------------------
-- p_from siempre es una medianoche local. Los días completos salen de los
-- agregados diarios; el tramo final incompleto (hoy hasta la hora actual),
-- de mv_scrobble escucha a escucha.
create function analytics._agg(p_entity text, p_from timestamptz, p_to timestamptz)
returns table (key text, plays bigint, minutes numeric, minutes_est numeric, last_played timestamptz)
language plpgsql stable as $$
declare
    d_from       date := (p_from at time zone 'Europe/Madrid')::date;
    d_full_end   date := (p_to at time zone 'Europe/Madrid')::date;          -- exclusivo
    partial_from timestamptz := greatest(analytics.local_midnight(d_full_end), p_from);
begin
    if p_entity not in ('track', 'artist', 'album') then
        raise exception 'Entidad no válida: % (usa track, artist o album)', p_entity;
    end if;
    return query
    with parts as (
        select t.track_key::text as k, t.plays, t.minutes, t.minutes_est, t.last_played
          from analytics.mv_daily_track t
         where p_entity = 'track' and t.local_date >= d_from and t.local_date < d_full_end
        union all
        select a.artist_key::text, a.plays, a.minutes, a.minutes_est, a.last_played
          from analytics.mv_daily_artist a
         where p_entity = 'artist' and a.local_date >= d_from and a.local_date < d_full_end
        union all
        select b.album_group, b.plays, b.minutes, b.minutes_est, b.last_played
          from analytics.mv_daily_album b
         where p_entity = 'album' and b.local_date >= d_from and b.local_date < d_full_end
        union all
        select case p_entity when 'track' then s.track_key::text
                             when 'artist' then s.artist_key::text
                             else s.album_group end,
               1::bigint, s.minutes, case when s.minutes_est then s.minutes else 0 end, s.played_at_utc
          from analytics.mv_scrobble s
         where s.played_at_utc >= partial_from and s.played_at_utc < p_to
           and (p_entity <> 'album' or s.album_group is not null)
    )
    select p.k, sum(p.plays)::bigint, sum(p.minutes), sum(p.minutes_est), max(p.last_played)
      from parts p group by p.k;
end $$;

-- Clasificación: escuchas → minutos → escucha más reciente.
create function analytics._ranked(p_entity text, p_from timestamptz, p_to timestamptz)
returns table (rank int, key text, plays bigint, minutes numeric, minutes_est numeric, last_played timestamptz)
language sql stable as $$
    select (row_number() over (order by a.plays desc, a.minutes desc, a.last_played desc, a.key))::int,
           a.key, a.plays, a.minutes, a.minutes_est, a.last_played
      from analytics._agg(p_entity, p_from, p_to) a
$$;

-- ---------------------------------------------------------------------
-- KPIs del periodo y del anterior equivalente (dos filas)
-- ---------------------------------------------------------------------
create function analytics.kpis(p_period text, p_anchor date, p_now timestamptz default now())
returns table (periodo text, desde timestamptz, hasta timestamptz, plays bigint, minutes numeric,
               minutes_est_pct numeric, artists bigint, albums bigint, tracks bigint, discoveries bigint)
language plpgsql stable as $$
declare b record;
begin
    select * into b from analytics.period_bounds(p_period, p_anchor, p_now);
    return query
    with ranges(periodo, f, t) as (values ('actual', b.cur_from, b.cur_to), ('anterior', b.prev_from, b.prev_to))
    select r.periodo, r.f, r.t,
           coalesce(tr.plays, 0), coalesce(tr.minutes, 0),
           case when coalesce(tr.minutes, 0) > 0 then round(100 * tr.minutes_est / tr.minutes, 1) else 0 end,
           (select count(*) from analytics._agg('artist', r.f, r.t)),
           (select count(*) from analytics._agg('album', r.f, r.t)),
           coalesce(tr.n, 0),
           (select count(*) from analytics.mv_first_play fp
             where fp.entity = 'artist' and fp.first_played >= r.f and fp.first_played < r.t)
      from ranges r
      cross join lateral (
            select sum(a.plays)::bigint as plays, sum(a.minutes) as minutes, sum(a.minutes_est) as minutes_est,
                   count(*) as n
              from analytics._agg('track', r.f, r.t) a
      ) tr;
end $$;

-- ---------------------------------------------------------------------
-- Serie del periodo frente al anterior (barras "Escuchas por día")
-- ---------------------------------------------------------------------
-- day → por hora · week y month → por día · year → por mes.
-- Las casillas futuras del periodo en curso salen con cur_plays nulo.
create function analytics.series(p_period text, p_anchor date, p_now timestamptz default now())
returns table (bucket int, cur_start timestamp, cur_plays bigint, prev_start timestamp, prev_plays bigint)
language plpgsql stable as $$
declare
    b      record;
    step   interval;
    n      int;
    cur_s  timestamp;
    prev_s timestamp;
    unit   interval;
begin
    select * into b from analytics.period_bounds(p_period, p_anchor, p_now);
    step := case p_period when 'day' then interval '1 hour' when 'year' then interval '1 month' else interval '1 day' end;
    unit := case p_period when 'day' then interval '1 day' when 'week' then interval '1 week'
                          when 'month' then interval '1 month' else interval '1 year' end;
    cur_s  := b.first_day::timestamp;
    prev_s := (b.first_day - unit)::timestamp;
    n := case p_period when 'day' then 24 when 'week' then 7 when 'year' then 12
                       else extract(day from (cur_s + unit - interval '1 day'))::int end;
    return query
    with buckets as (
        select g.i, cur_s + step * g.i as cs, prev_s + step * g.i as ps
          from generate_series(0, n - 1) as g(i)
    ),
    cur as (
        select s.played_at_utc at time zone 'Europe/Madrid' as lt from analytics.mv_scrobble s
         where s.played_at_utc >= b.cur_from and s.played_at_utc < b.cur_to
    ),
    prev as (
        -- El anterior se muestra COMPLETO (las barras comparan forma, no el tramo)
        select s.played_at_utc at time zone 'Europe/Madrid' as lt from analytics.mv_scrobble s
         where s.played_at_utc >= b.prev_from and s.played_at_utc < b.cur_from
    )
    select bk.i,
           bk.cs,
           case when bk.cs > (b.cur_to at time zone 'Europe/Madrid') then null
                else (select count(*) from cur c where c.lt >= bk.cs and c.lt < bk.cs + step) end,
           bk.ps,
           (select count(*) from prev p where p.lt >= bk.ps and p.lt < bk.ps + step)
      from buckets bk
     order by bk.i;
end $$;

-- ---------------------------------------------------------------------
-- Tops con movimiento
-- ---------------------------------------------------------------------
-- Movimiento frente al top 50 del periodo anterior equivalente:
--   up (▲ n) · down (▼ n) · same (=) · new (NUEVO: no estaba en el top 50).
-- daily: escuchas por día del periodo (por hora si el periodo es un día).
create function analytics.top(p_entity text, p_period text, p_anchor date, p_limit int default 10,
                              p_offset int default 0, p_now timestamptz default now())
returns table (rank int, key text, name text, subtitle text, image_url text, macro text,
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

-- ---------------------------------------------------------------------
-- Datos destacados de un top
-- ---------------------------------------------------------------------
-- leader_streak: periodos consecutivos (incluido el actual) con el mismo nº 1.
-- new_in_top10: elementos NUEVOS en el top 10. top10_share: % de escuchas del top 10.
create function analytics.top_insights(p_entity text, p_period text, p_anchor date, p_now timestamptz default now(),
                                       p_max_back int default 104)
returns table (leader_key text, leader_name text, leader_streak int, new_in_top10 int, top10_share numeric)
language plpgsql stable as $$
declare
    unit   interval;
    lead_k text;
    streak int := 1;
    a      date := p_anchor;
    b      record;
    k      text;
begin
    unit := case p_period when 'day' then interval '1 day' when 'week' then interval '1 week'
                          when 'month' then interval '1 month' else interval '1 year' end;
    select t.key, t.name into lead_k, leader_name from analytics.top(p_entity, p_period, p_anchor, 1, 0, p_now) t;
    leader_key := lead_k;
    if lead_k is not null then
        for i in 1 .. p_max_back loop
            a := (a - unit)::date;
            select * into b from analytics.period_bounds(p_period, a, p_now);
            select r.key into k from analytics._ranked(p_entity, b.cur_from, b.cur_to) r where r.rank = 1;
            exit when k is distinct from lead_k;
            streak := streak + 1;
        end loop;
    else
        streak := 0;
    end if;
    leader_streak := streak;
    select count(*)::int into new_in_top10
      from analytics.top(p_entity, p_period, p_anchor, 10, 0, p_now) t where t.movement = 'new';
    select * into b from analytics.period_bounds(p_period, p_anchor, p_now);
    select case when sum(r.plays) > 0
                then round(100.0 * sum(r.plays) filter (where r.rank <= 10) / sum(r.plays), 1) else 0 end
      into top10_share
      from analytics._ranked(p_entity, b.cur_from, b.cur_to) r;
    return next;
end $$;

-- ---------------------------------------------------------------------
-- Reloj: hora × día de la semana, como media por día
-- ---------------------------------------------------------------------
-- avg_plays = escuchas de esa hora y ese día de la semana ÷ nº de esos días
-- (lunes, martes…) en el rango. p_filter: todos | laborables | finde.
create function analytics.clock(p_from date, p_to date, p_filter text default 'todos')
returns table (dow smallint, hour smallint, plays bigint, days int, avg_plays numeric)
language sql stable as $$
    with days as (
        select d.dow, count(*)::int as n
          from analytics.dim_date d
         where d.date between p_from and p_to
           and (p_filter = 'todos' or (p_filter = 'laborables' and not d.is_weekend)
                or (p_filter = 'finde' and d.is_weekend))
         group by d.dow
    ),
    plays as (
        select dd.dow, h.local_hour, sum(h.plays)::bigint as plays
          from analytics.mv_daily_hour h join analytics.dim_date dd on dd.date = h.local_date
         where h.local_date between p_from and p_to
         group by 1, 2
    )
    select dy.dow, hr.h::smallint, coalesce(p.plays, 0), dy.n,
           round(coalesce(p.plays, 0)::numeric / dy.n, 2)
      from days dy
      cross join generate_series(0, 23) as hr(h)
      left join plays p on p.dow = dy.dow and p.local_hour = hr.h
     order by 1, 2
$$;

-- ---------------------------------------------------------------------
-- Franjas del día: madrugada 0–6 · mañana 6–14 · tarde 14–21 · noche 21–24
-- ---------------------------------------------------------------------
create function analytics.franjas(p_from date, p_to date, p_filter text default 'todos')
returns table (orden int, franja text, desde smallint, hasta smallint, plays bigint, pct numeric,
               artist_key bigint, artist_name text, artist_image text, macro text)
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
           ta.artist_key, ai.name, ai.image_url, tm.macro
      from franjas fr
      left join tot t on t.f = fr.f
      left join top_artist ta on ta.f = fr.f
      left join analytics.mv_artist_info ai on ai.artist_key = ta.artist_key
      left join top_macro tm on tm.f = fr.f
     order by fr.f
$$;

-- ---------------------------------------------------------------------
-- Obsesión: la pista con más exceso de escuchas en 7 días
-- ---------------------------------------------------------------------
-- Ventana: los 7 días que acaban en p_anchor. Base: los 90 días anteriores.
--   media_semanal = escuchas 90 días ÷ (90/7)
--   exceso        = escuchas 7 días − media_semanal          (orden)
--   ratio         = escuchas 7 días ÷ ((escuchas 90 días + 1) ÷ (90/7))   (suavizado)
-- Requisitos: ≥ 5 escuchas en los 7 días y ratio ≥ 2.
-- Incluye escuchas por día y el máximo de escuchas seguidas (y su día).
create function analytics.obsession(p_anchor date default ((now() at time zone 'Europe/Madrid')::date),
                                    p_limit int default 1)
returns table (rank int, track_key bigint, name text, artist_name text, cover_url text,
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
    select r.rk, r.track_key, ti.name, ti.artist_name, ti.cover_url,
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

-- ---------------------------------------------------------------------
-- Rachas: días seguidos con al menos una escucha (hora local)
-- ---------------------------------------------------------------------
-- La racha actual sigue viva hasta medianoche: si hoy aún no hay escuchas,
-- cuenta hasta ayer.
create function analytics.streaks(p_now timestamptz default now())
returns table (current_len int, current_from date, current_to date, played_today boolean,
               best_len int, best_from date, best_to date)
language sql stable as $$
    with today as (select (p_now at time zone 'Europe/Madrid')::date as d),
    days as (
        select distinct h.local_date as d from analytics.mv_daily_hour h, today
         where h.plays > 0 and h.local_date <= today.d
    ),
    islands as (
        select min(d) as f, max(d) as t, count(*)::int as n
          from (select d, d - (row_number() over (order by d))::int as grp from days) x
         group by grp
    ),
    cur as (
        select i.* from islands i, today
         where i.t = today.d or i.t = today.d - 1
         order by i.t desc limit 1
    ),
    best as (select i.* from islands i order by i.n desc, i.t desc limit 1)
    select coalesce((select n from cur), 0), (select f from cur), (select t from cur),
           exists (select 1 from days, today where days.d = today.d),
           coalesce((select n from best), 0), (select f from best), (select t from best)
$$;

-- ---------------------------------------------------------------------
-- Calendario diario (heatmap)
-- ---------------------------------------------------------------------
create function analytics.calendar(p_from date, p_to date)
returns table (date date, dow smallint, plays bigint, minutes numeric)
language sql stable as $$
    select d.date, d.dow, coalesce(sum(h.plays), 0)::bigint, round(coalesce(sum(h.minutes), 0), 1)
      from analytics.dim_date d
      left join analytics.mv_daily_hour h on h.local_date = d.date
     where d.date between p_from and p_to
     group by d.date, d.dow
     order by d.date
$$;

-- ---------------------------------------------------------------------
-- Macrogéneros por semana o mes (streamgraph)
-- ---------------------------------------------------------------------
create function analytics.macro_series(p_grain text, p_from date, p_to date)
returns table (bucket_start date, macro text, sort_order smallint, plays bigint)
language sql stable as $$
    select (case p_grain when 'week' then date_trunc('week', m.local_date) else date_trunc('month', m.local_date) end)::date,
           m.macro, mg.sort_order, sum(m.plays)::bigint
      from analytics.mv_daily_macro m
      join public.macro_genre mg using (macro)
     where m.local_date between p_from and p_to
     group by 1, 2, 3
     order by 1, 3
$$;

-- Ninguna función ni vista es accesible desde la API pública.
revoke all on all tables in schema analytics from public;
revoke execute on all functions in schema analytics from public;
