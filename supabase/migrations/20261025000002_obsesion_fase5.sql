-- =====================================================================
-- Sona · Migración 0018 · Pantalla 05 Obsesión (Fase 5)
-- =====================================================================
-- Definiciones (aprobadas el 25/10/2026):
-- * Obsesión de canción / álbum / artista = la de mayor exceso de escuchas
--   en 7 días sobre su media semanal de los 90 anteriores, con ratio ≥ 2 y
--   un mínimo de escuchas en los 7 días: 5 (canción), 8 (álbum), 10 (artista).
-- * mv_obsession_week: la obsesión de cada semana natural (lunes–domingo)
--   desde 2017, para los tres tipos. Para el histórico, la media es la de las
--   13 semanas anteriores (91 días, casi igual que los 90 de la obsesión en
--   vivo y mucho más rápida de calcular).
-- * Obsesión típica (mv_obsession_typical): tus obsesiones "de flechazo"
--   (la semana de obsesión cae en los 60 días siguientes a la primera
--   escucha) alineadas en su primera escucha; para cada día, la MEDIANA de
--   sus escuchas de 7 días móviles normalizadas a su pico.
-- * Estado: «Sigue sonando» (alguna escucha en 14 días), «Olvidada» (ninguna)
--   y «Ha vuelto» (tras su semana pasó ≥ 60 días sin sonar y ha vuelto en los
--   últimos 14).
-- * Récords: más veces seguidas, más escuchas de una canción en un día,
--   obsesión más larga (semanas seguidas como obsesión de la semana) y
--   artista con más canciones que han sido obsesión.
-- * En el radar: canciones con ≥ 3 escuchas en 7 días y ratio ≥ 1,5 que no
--   llegan a obsesión y van en subida (media de los 3 últimos días por
--   encima de la de los 4 anteriores).
-- Solo crea vistas materializadas (derivadas) y funciones: no toca datos.
-- =====================================================================

-- ---------------------------------------------------------------------
-- Escuchas diarias de canción, artista o álbum con una clave de texto común
-- ---------------------------------------------------------------------
create view analytics.v_daily_entity as
select 'track'::text as entity, track_key::text as key, local_date, plays from analytics.mv_daily_track
union all
select 'artist', artist_key::text, local_date, plays from analytics.mv_daily_artist
union all
select 'album', album_group, local_date, plays from analytics.mv_daily_album;

-- La vista compara la clave como texto: índices sobre esa misma expresión
-- para que las búsquedas de una canción o un artista concretos sean rápidas.
create index mv_daily_track_key_text_idx on analytics.mv_daily_track ((track_key::text), local_date);
create index mv_daily_artist_key_text_idx on analytics.mv_daily_artist ((artist_key::text), local_date);

create function analytics.obsession_min_plays(p_entity text) returns int
language sql immutable as $$
    select case p_entity when 'track' then 5 when 'album' then 8 else 10 end
$$;

-- ---------------------------------------------------------------------
-- La obsesión de cada semana
-- ---------------------------------------------------------------------
create materialized view analytics.mv_obsession_week as
with w as (
    select entity, key, date_trunc('week', local_date)::date as week_start, sum(plays)::int as plays
      from analytics.v_daily_entity
     group by 1, 2, 3
),
s as (
    select w.*,
           coalesce(sum(w.plays) over (partition by w.entity, w.key order by (w.week_start - date '2000-01-03') / 7
                                       range between 13 preceding and 1 preceding), 0) as prev13
      from w
),
scored as (
    select entity, key, week_start, plays,
           prev13 / 13.0                       as weekly_avg,
           plays - prev13 / 13.0               as excess,
           plays / ((prev13 + 1) / 13.0)       as ratio
      from s
     where plays >= analytics.obsession_min_plays(entity)
),
ranked as (
    select scored.*, row_number() over (partition by entity, week_start order by excess desc, plays desc, key) as rk
      from scored
     where ratio >= 2
)
select entity, week_start, key, plays as plays_7d, round(weekly_avg, 2) as weekly_avg,
       round(excess, 2) as excess, round(ratio, 1) as ratio
  from ranked where rk = 1;
create unique index on analytics.mv_obsession_week (entity, week_start);
create index on analytics.mv_obsession_week (entity, key);

-- ---------------------------------------------------------------------
-- Tu obsesión típica (curva de 90 días desde la primera escucha)
-- ---------------------------------------------------------------------
create materialized view analytics.mv_obsession_typical as
with o as (
    select distinct w.entity, w.key, (f.first_played at time zone 'Europe/Madrid')::date as first_day
      from analytics.mv_obsession_week w
      join analytics.mv_first_play f on f.entity = w.entity and f.key = w.key
     where w.week_start <= (f.first_played at time zone 'Europe/Madrid')::date + 60
       and f.first_played >= timestamptz '2017-10-01 00:00+02'   -- antes no se sabe cuándo empezó
),
days as (
    select o.entity, o.key, g.i, coalesce(d.plays, 0) as plays
      from o
     cross join generate_series(0, 89) as g(i)
      left join analytics.v_daily_entity d on d.entity = o.entity and d.key = o.key and d.local_date = o.first_day + g.i
),
roll as (
    select entity, key, i, sum(plays) over (partition by entity, key order by i rows between 6 preceding and current row) as r
      from days
),
norm as (
    select entity, key, i, r::numeric / nullif(max(r) over (partition by entity, key), 0) as v
      from roll
)
select entity, i as day, round(percentile_cont(0.5) within group (order by v)::numeric, 4) as value,
       count(distinct key)::int as n
  from norm group by entity, i;
create unique index on analytics.mv_obsession_typical (entity, day);

-- ---------------------------------------------------------------------
-- Récords de bucle
-- ---------------------------------------------------------------------
create materialized view analytics.mv_loop_records as
with runs as (
    -- Tramos de escuchas seguidas de la misma canción
    select g.track_key, count(*)::int as n, min(g.local_date) as d
      from (
            select x.track_key, x.local_date,
                   sum(x.brk) over (order by x.played_at_utc, x.scrobble_id) as grp
              from (
                    select s.track_key, s.local_date, s.played_at_utc, s.scrobble_id,
                           case when s.track_key = lag(s.track_key) over (order by s.played_at_utc, s.scrobble_id)
                                then 0 else 1 end as brk
                      from analytics.mv_scrobble s
                   ) x
           ) g
     group by g.track_key, g.grp
),
streak_weeks as (
    -- Semanas seguidas como obsesión de la semana (canciones)
    select key, count(*)::int as n, min(week_start) as d_from, max(week_start) + 6 as d_to
      from (
            select key, week_start,
                   week_start - (row_number() over (partition by key order by week_start) * 7)::int as grp
              from analytics.mv_obsession_week where entity = 'track'
           ) z
     group by key, grp
),
by_artist as (
    select t.artist_key, count(distinct w.key)::int as n, min(w.week_start) as d_from
      from analytics.mv_obsession_week w
      join public.dim_track t on t.track_key::text = w.key
     where w.entity = 'track'
     group by t.artist_key
)
(select 'seguidas'::text as record, track_key::text as key, n as value, d as d_from, d as d_to
   from runs order by n desc, d desc limit 1)
union all
(select 'dia', track_key::text, plays::int, local_date, local_date
   from analytics.mv_daily_track order by plays desc, local_date desc limit 1)
union all
(select 'semanas', key, n, d_from, d_to from streak_weeks order by n desc, d_to desc limit 1)
union all
(select 'artista', artist_key::text, n, d_from, null from by_artist order by n desc, d_from limit 1);
create unique index on analytics.mv_loop_records (record);

-- ---------------------------------------------------------------------
-- Datos para mostrar de una clave (canción, artista o álbum)
-- ---------------------------------------------------------------------
create function analytics.entity_display(p_entity text, p_key text)
returns table (name text, artist_name text, album_name text, macro text, image text, image_md text, image_sm text)
language sql stable as $$
    select ti.name, ti.artist_name, ti.album_name, null::text, ti.cover_url, ti.cover_md, ti.cover_sm
      from analytics.mv_track_info ti where p_entity = 'track' and ti.track_key::text = p_key
    union all
    select ai.name, null, null, ai.macro, ai.image_url, ai.image_md, ai.image_sm
      from analytics.mv_artist_info ai where p_entity = 'artist' and ai.artist_key::text = p_key
    union all
    select bi.name, bi.artist_name, null, null, bi.cover_url, bi.cover_md, bi.cover_sm
      from analytics.mv_album_info bi where p_entity = 'album' and bi.album_group = p_key
$$;

-- ---------------------------------------------------------------------
-- La obsesión del momento, con todo lo que enseña la pantalla
-- ---------------------------------------------------------------------
create function analytics.obsession_detail(p_entity text, p_anchor date)
returns jsonb
language plpgsql stable as $$
declare
    o         record;
    disp      record;
    first_day date;
    total7    bigint;
    last3     numeric;
    prev4     numeric;
    extra     jsonb := '{}'::jsonb;
    fr        record;
    typical   jsonb := null;
    peak_roll numeric;
begin
    -- 1. Quién es la obsesión (misma regla que analytics.obsession, generalizada)
    select w.key, w.p7, w.p90, w.p90 / (90 / 7.0) as weekly_avg, w.p7 / ((w.p90 + 1) / (90 / 7.0)) as ratio
      into o
      from (
            select d.key,
                   sum(d.plays) filter (where d.local_date > p_anchor - 7)                 as p7,
                   coalesce(sum(d.plays) filter (where d.local_date <= p_anchor - 7), 0)   as p90
              from analytics.v_daily_entity d
             where d.entity = p_entity and d.local_date between p_anchor - 96 and p_anchor
             group by d.key
           ) w
     where w.p7 >= analytics.obsession_min_plays(p_entity)
       and w.p7 / ((w.p90 + 1) / (90 / 7.0)) >= 2
     order by w.p7 - w.p90 / (90 / 7.0) desc, w.p7 desc, w.key
     limit 1;
    if o.key is null then
        return null;
    end if;

    select * into disp from analytics.entity_display(p_entity, o.key);
    select (f.first_played at time zone 'Europe/Madrid')::date into first_day
      from analytics.mv_first_play f where f.entity = p_entity and f.key = o.key;
    select coalesce(sum(t.plays), 0) into total7
      from analytics.mv_daily_track t where t.local_date > p_anchor - 7 and t.local_date <= p_anchor;

    -- 2. Tendencia: media de los 3 últimos días frente a la de los 4 anteriores
    select coalesce(sum(d.plays) filter (where d.local_date > p_anchor - 3), 0) / 3.0,
           coalesce(sum(d.plays) filter (where d.local_date <= p_anchor - 3), 0) / 4.0
      into last3, prev4
      from analytics.v_daily_entity d
     where d.entity = p_entity and d.key = o.key and d.local_date between p_anchor - 6 and p_anchor;

    -- 3. Dato propio de cada tipo
    if p_entity = 'track' then
        select jsonb_build_object('max_streak', ru.n, 'max_streak_date', ru.d) into extra
          from (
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
               ) ru
         where ru.track_key::text = o.key
         order by ru.n desc, ru.d desc limit 1;
    elsif p_entity = 'artist' then
        select jsonb_build_object(
                   'days_in_a_row', (
                       -- días seguidos con escuchas que terminan hoy (o ayer, si hoy aún no ha sonado):
                       -- en fechas consecutivas, fecha + nº de fila (de la más reciente hacia atrás) es constante
                       with z as (
                           select d.local_date,
                                  d.local_date + (row_number() over (order by d.local_date desc))::int as g
                             from analytics.mv_daily_artist d
                            where d.artist_key::text = o.key and d.local_date <= p_anchor and d.local_date > p_anchor - 400)
                       select case when (select max(local_date) from z) >= p_anchor - 1
                                   then (select count(*) from z where g = (select g from z order by local_date desc limit 1))
                                   else 0 end),
                   'tracks_7d', (select count(distinct s.track_key) from analytics.mv_scrobble s
                                  where s.artist_key::text = o.key and s.local_date between p_anchor - 6 and p_anchor))
          into extra;
    else
        select jsonb_build_object(
                   'tracks_heard', (select count(distinct s.track_key) from analytics.mv_scrobble s where s.album_group = o.key),
                   'total_tracks', (select max(al.total_tracks) from public.dim_album al where al.album_group = o.key))
          into extra;
    end if;

    -- 4. Franja del día en la que más suena (últimos 30 días)
    select z.franja, round(100.0 * z.n / sum(z.n) over (), 0) as pct into fr
      from (
            select case when s.local_hour < 6 then 'madrugada' when s.local_hour < 14 then 'mañana'
                        when s.local_hour < 21 then 'tarde' else 'noche' end as franja, count(*) as n
              from analytics.mv_scrobble s
             where s.local_date between p_anchor - 29 and p_anchor
               and case p_entity when 'track' then s.track_key::text when 'artist' then s.artist_key::text
                                 else s.album_group end = o.key
             group by 1
           ) z
     order by z.n desc limit 1;

    -- 5. Obsesión típica: solo si empezó hace poco (si ya la conocías, no se compara)
    if first_day >= p_anchor - 60 then
        select max(r) into peak_roll from (
            select sum(d.plays) over (order by d.local_date rows between 6 preceding and current row) as r
              from analytics.v_daily_entity d
             where d.entity = p_entity and d.key = o.key and d.local_date between first_day and p_anchor
        ) z;
        select jsonb_build_object(
                   'n', max(t.n),
                   'peak_day', (array_agg(t.day order by t.value desc, t.day))[1],
                   'curve', jsonb_agg(t.value order by t.day),
                   'scale', peak_roll / 7.0)
          into typical
          from analytics.mv_obsession_typical t where t.entity = p_entity;
    end if;

    return jsonb_build_object(
        'entity', p_entity, 'key', o.key,
        'name', disp.name, 'artist_name', disp.artist_name, 'album_name', disp.album_name, 'macro', disp.macro,
        'image', disp.image, 'image_md', disp.image_md, 'image_sm', disp.image_sm,
        'plays_7d', o.p7, 'weekly_avg', round(o.weekly_avg, 2), 'ratio', round(o.ratio, 1),
        'share_pct', case when total7 > 0 then round(100.0 * o.p7 / total7, 0) else 0 end,
        'first_day', first_day, 'day_n', p_anchor - first_day + 1,
        'trend', case when last3 > prev4 * 1.2 then 'up' when last3 < prev4 * 0.8 then 'down' else 'same' end,
        'franja', fr.franja, 'franja_pct', fr.pct,
        'extra', extra,
        'daily', (select jsonb_agg(jsonb_build_object('fecha', dd.date, 'escuchas', coalesce(d.plays, 0)) order by dd.date)
                    from analytics.dim_date dd
                    left join analytics.v_daily_entity d on d.entity = p_entity and d.key = o.key and d.local_date = dd.date
                   where dd.date between p_anchor - 29 and p_anchor),
        'typical', typical
    );
end $$;

-- ---------------------------------------------------------------------
-- En el radar
-- ---------------------------------------------------------------------
create function analytics.obsession_radar(p_anchor date, p_limit int default 3)
returns table (track_key bigint, name text, artist_name text, album_name text, cover_sm text,
               plays_7d bigint, weekly_avg numeric, ratio numeric, daily int[])
language sql stable as $$
    with w as (
        select t.track_key,
               sum(t.plays) filter (where t.local_date > p_anchor - 7)                  as p7,
               coalesce(sum(t.plays) filter (where t.local_date <= p_anchor - 7), 0)    as p90,
               coalesce(sum(t.plays) filter (where t.local_date > p_anchor - 3), 0) / 3.0 as last3,
               coalesce(sum(t.plays) filter (where t.local_date between p_anchor - 6 and p_anchor - 3), 0) / 4.0 as prev4
          from analytics.mv_daily_track t
         where t.local_date between p_anchor - 96 and p_anchor
         group by t.track_key
    ),
    scored as (
        select w.*, w.p7 / ((w.p90 + 1) / (90 / 7.0)) as ratio from w where w.p7 >= 3
    )
    select s.track_key, ti.name, ti.artist_name, ti.album_name, ti.cover_sm, s.p7,
           round(s.p90 / (90 / 7.0), 2), round(s.ratio, 1),
           (select array_agg(coalesce(t.plays, 0)::int order by dd.date)
              from analytics.dim_date dd
              left join analytics.mv_daily_track t on t.track_key = s.track_key and t.local_date = dd.date
             where dd.date between p_anchor - 6 and p_anchor)
      from scored s
      join analytics.mv_track_info ti using (track_key)
     where s.ratio >= 1.5
       and not (s.p7 >= analytics.obsession_min_plays('track') and s.ratio >= 2)   -- aún no es obsesión
       and s.last3 > s.prev4                                                        -- va en subida
     order by s.ratio desc, s.p7 desc, s.track_key
     limit p_limit
$$;

-- ---------------------------------------------------------------------
-- Tus obsesiones, semana a semana o mes a mes
-- ---------------------------------------------------------------------
create function analytics.obsession_history(p_entity text, p_by text, p_today date, p_limit int default 12)
returns table (period_start date, key text, name text, artist_name text, album_name text,
               image text, image_md text, plays_7d int, status text)
language sql stable as $$
    with picks as (
        -- Cada semana cuenta en el mes de su jueves (como las semanas ISO)
        select distinct on (case when p_by = 'month' then date_trunc('month', w.week_start + 3)::date else w.week_start end)
               case when p_by = 'month' then date_trunc('month', w.week_start + 3)::date else w.week_start end as period_start,
               w.key, w.week_start, w.plays_7d
          from analytics.mv_obsession_week w
         where w.entity = p_entity and w.week_start <= p_today
         order by 1 desc, w.excess desc
    ),
    recent as (select * from picks order by period_start desc limit p_limit),
    plays as (
        -- días con escuchas de cada una desde el inicio de su semana
        select r.period_start, d.local_date
          from recent r
          join analytics.v_daily_entity d on d.entity = p_entity and d.key = r.key
                                         and d.local_date >= r.week_start and d.local_date <= p_today
    ),
    gaps as (
        select period_start, max(local_date) as last_day,
               max(gap) as max_gap
          from (select period_start, local_date,
                       local_date - lag(local_date) over (partition by period_start order by local_date) as gap
                  from plays) z
         group by period_start
    )
    select r.period_start, r.key, disp.name, disp.artist_name, disp.album_name, disp.image, disp.image_md, r.plays_7d,
           case when g.last_day is null or g.last_day < p_today - 13 then 'olvido'
                when g.max_gap >= 60 then 'vuelta'
                else 'vivo' end
      from recent r
      left join gaps g using (period_start)
      cross join lateral analytics.entity_display(p_entity, r.key) disp
     order by r.period_start desc
$$;

-- ---------------------------------------------------------------------
-- Récords con sus datos para mostrar
-- ---------------------------------------------------------------------
create function analytics.loop_records()
returns table (record text, key text, value int, d_from date, d_to date, name text, artist_name text,
               album_name text, image_sm text)
language sql stable as $$
    select r.record, r.key, r.value, r.d_from, r.d_to, disp.name, disp.artist_name, disp.album_name, disp.image_sm
      from analytics.mv_loop_records r
      cross join lateral analytics.entity_display(case when r.record = 'artista' then 'artist' else 'track' end, r.key) disp
$$;

-- ---------------------------------------------------------------------
-- Capa de acceso de la web
-- ---------------------------------------------------------------------
create function public.api_obsession_detail(p_entity text, p_anchor date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    if p_entity not in ('track', 'artist', 'album') then
        raise exception 'Tipo no válido: %', p_entity;
    end if;
    return analytics.obsession_detail(p_entity, p_anchor);
end $$;

create function public.api_obsession_radar(p_anchor date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select coalesce(jsonb_agg(to_jsonb(x)), '[]'::jsonb) from analytics.obsession_radar(p_anchor) x);
end $$;

create function public.api_obsession_history(p_entity text, p_by text, p_today date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select coalesce(jsonb_agg(to_jsonb(x)), '[]'::jsonb)
              from analytics.obsession_history(p_entity, p_by, p_today) x);
end $$;

create function public.api_loop_records() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select coalesce(jsonb_agg(to_jsonb(x)), '[]'::jsonb) from analytics.loop_records() x);
end $$;

revoke all on all tables in schema analytics from public;
revoke execute on all functions in schema analytics from public;
revoke execute on function public.api_obsession_detail(text, date), public.api_obsession_radar(date),
       public.api_obsession_history(text, text, date), public.api_loop_records() from public;
do $$
begin
    if exists (select 1 from pg_roles where rolname = 'authenticated') then
        execute 'grant execute on function public.api_obsession_detail(text, date), public.api_obsession_radar(date),
                 public.api_obsession_history(text, text, date), public.api_loop_records() to authenticated';
        execute 'revoke execute on function public.api_obsession_detail(text, date), public.api_obsession_radar(date),
                 public.api_obsession_history(text, text, date), public.api_loop_records() from anon';
    end if;
end $$;
