-- =====================================================================
-- Sona · Migración 0025 · Pantalla 04 Géneros (Fase 5)
-- =====================================================================
-- Definiciones (plan aprobado el 25/10/2026):
-- * Periodos: semana, mes, año o «siempre» (todo el historial, sin
--   comparación). El periodo en curso se compara con el mismo tramo del
--   anterior, por días completos (como en Descubrir).
-- * Cada escucha cuenta en el macrogénero principal de su artista; la web
--   agrupa los 12 macrogéneros en 7 grupos de color (analytics.macro_group).
-- * Variedad = entropía de Shannon sobre los 12 macrogéneros, de 0 a 100,
--   SIN contar «Sin género» (es un dato que falta, no variedad). «Más variado
--   que el X % de tus meses» (o semanas, o años): solo cuentan los periodos
--   con 100 escuchas o más.
-- * Macrogéneros que sonaron = los que tienen 3 escuchas o más (de 12).
-- * Microgéneros = géneros de Last.fm de cada artista (ya limpios: sin países,
--   décadas…), solo los 3 de más peso que no sean genéricos («pop», «indie»,
--   «rock», «electronic»…), sumando las escuchas de sus artistas.
-- * Mejor momento de un grupo = el trimestre en que más pesa, entre los que
--   tienen 300 escuchas o más.
-- * Tu día en géneros = las 4 franjas del Reloj (0–6, 6–14, 14–21, 21–24 h).
-- * Río = escuchas por trimestre y grupo desde julio de 2017; las marcas son
--   las eras de Viaje (mv_eras).
-- Crea dos vistas materializadas derivadas y funciones: no toca datos.
-- =====================================================================

-- Los 3 microgéneros de cada artista
create materialized view analytics.mv_artist_micro as
select artist_key, name, rn
  from (select b.artist_key, g.name,
               row_number() over (partition by b.artist_key order by b.weight desc, g.name) as rn
          from public.bridge_artist_genre b
          join public.dim_genre g using (genre_key)
          join public.genre_macro gm using (genre_key)
         where not gm.generic) z
 where rn <= 3;
create unique index on analytics.mv_artist_micro (artist_key, name);

-- Escuchas por día, franja del Reloj y macrogénero
create materialized view analytics.mv_daily_franja_macro as
select s.local_date,
       (case when s.local_hour < 6 then 1 when s.local_hour < 14 then 2 when s.local_hour < 21 then 3 else 4 end)::smallint as franja,
       coalesce(m.macro, 'Sin género') as macro,
       count(*)::int as plays
  from analytics.mv_scrobble s
  left join public.artist_macro_genre m using (artist_key)
 group by 1, 2, 3;
create unique index on analytics.mv_daily_franja_macro (local_date, franja, macro);

-- ---------------------------------------------------------------------
-- Rango del periodo en días (y el del periodo anterior, mismo tramo)
-- ---------------------------------------------------------------------
create function analytics.genre_range(p_period text, p_anchor date, p_now timestamptz default now())
returns table (cur_from date, cur_to date, prev_from date, prev_to date, grain text)
language plpgsql stable as $$
declare
    b record;
    today date := (p_now at time zone 'Europe/Madrid')::date;
begin
    if p_period = 'all' then
        return query select (select min(local_date) from analytics.mv_daily_macro), today, null::date, null::date, 'all'::text;
        return;
    end if;
    select * into b from analytics.period_bounds(p_period, p_anchor, p_now);
    return query select b.first_day, least(b.last_day, today),
                        (b.prev_from at time zone 'Europe/Madrid')::date,
                        ((b.prev_to - interval '1 second') at time zone 'Europe/Madrid')::date,
                        p_period;
end $$;

-- Variedad (0–100) de unas escuchas por macrogénero
create function analytics.variety(p_mix jsonb)
returns numeric
language sql immutable as $$
    with v as (select value::numeric as n from jsonb_each_text(p_mix) where key <> 'Sin género'),
    t as (select sum(n) as tot from v)
    select case when t.tot > 0
                then round(100 * (- sum(v.n / t.tot * ln(v.n / t.tot)) filter (where v.n > 0)) / ln(12::numeric), 0) end
      from v, t
     group by t.tot
$$;

-- ---------------------------------------------------------------------
-- Resumen de géneros de un periodo
-- ---------------------------------------------------------------------
create function analytics.genre_overview(p_period text, p_anchor date, p_now timestamptz default now())
returns jsonb
language plpgsql stable as $$
declare
    r        record;
    mix_cur  jsonb;
    mix_prev jsonb;
    grain    text;
begin
    select * into r from analytics.genre_range(p_period, p_anchor, p_now);
    select coalesce(jsonb_object_agg(macro, plays), '{}') into mix_cur
      from (select macro, sum(plays)::int as plays from analytics.mv_daily_macro
             where local_date between r.cur_from and r.cur_to group by macro) z;
    select coalesce(jsonb_object_agg(macro, plays), '{}') into mix_prev
      from (select macro, sum(plays)::int as plays from analytics.mv_daily_macro
             where local_date between r.prev_from and r.prev_to group by macro) z;
    grain := case r.grain when 'week' then 'week' when 'year' then 'year' else 'month' end;

    return (
        with periods as (                              -- variedad de cada semana / mes / año con ≥ 100 escuchas
            select date_trunc(grain, local_date)::date as s, jsonb_object_agg(macro, plays) as mix, sum(plays) as n
              from (select date_trunc(grain, local_date)::date as local_date, macro, sum(plays)::int as plays
                      from analytics.mv_daily_macro group by 1, 2) z
             group by 1
        ),
        ranked as (
            select analytics.variety(mix) as v from periods
             where n >= 100 and s <> date_trunc(grain, r.cur_from)::date
        ),
        art_cur as (
            select artist_key, sum(plays)::int as plays from analytics.mv_daily_artist
             where local_date between r.cur_from and r.cur_to group by artist_key
        ),
        art_prev as (
            select artist_key, sum(plays)::int as plays from analytics.mv_daily_artist
             where local_date between r.prev_from and r.prev_to group by artist_key
        ),
        art as (
            select coalesce(c.artist_key, p.artist_key) as artist_key, coalesce(c.plays, 0) as cur, coalesce(p.plays, 0) as prev,
                   analytics.macro_group(coalesce(m.macro, 'Sin género')) as g
              from art_cur c full join art_prev p using (artist_key)
              left join public.artist_macro_genre m on m.artist_key = coalesce(c.artist_key, p.artist_key)
        ),
        top_art as (
            select g, jsonb_agg(jsonb_build_object('artist_key', a.artist_key, 'name', ai.name,
                                                   'image', coalesce(ai.image_url, ai.image_md, ai.image_sm),
                                                   'has_photo', ai.has_photo, 'plays', a.cur) order by a.cur desc) as artists
              from (select *, row_number() over (partition by g order by cur desc, artist_key) as rn from art where cur > 0) a
              join analytics.mv_artist_info ai using (artist_key)
             where a.rn <= 3
             group by g
        ),
        riser as (                                     -- el artista que más sube dentro de cada grupo
            select distinct on (a.g) a.g, ai.name, a.cur - a.prev as delta
              from art a join analytics.mv_artist_info ai using (artist_key)
             where a.cur > a.prev
             order by a.g, a.cur - a.prev desc, a.cur desc
        ),
        ever as (
            select analytics.macro_group(macro) as g, sum(plays) as plays from analytics.mv_daily_macro group by 1
        ),
        quarters as (
            select q, g, plays, sum(plays) over (partition by q) as tot
              from (select date_trunc('quarter', local_date)::date as q, analytics.macro_group(macro) as g, sum(plays) as plays
                      from analytics.mv_daily_macro group by 1, 2) z
        ),
        peak as (
            select distinct on (g) g, q, round(100.0 * plays / tot, 0) as pct
              from quarters where tot >= 300
             order by g, plays / tot desc, q desc
        ),
        micro as (                                     -- microgéneros de cada grupo en el periodo
            select g, jsonb_agg(name order by plays desc, name) filter (where rn <= 6) as tags
              from (select a.g, mm.name, sum(a.cur) as plays,
                           row_number() over (partition by a.g order by sum(a.cur) desc, mm.name) as rn
                      from art a join analytics.mv_artist_micro mm using (artist_key)
                     where a.cur > 0 group by a.g, mm.name) z
             group by g
        ),
        groups as (
            select g, row_number() over () as o from unnest(array['indie', 'pop', 'electronica', 'folk', 'rock', 'latina', 'resto']) g
        )
        select jsonb_build_object(
            'from', r.cur_from, 'to', r.cur_to, 'prev_from', r.prev_from, 'prev_to', r.prev_to,
            'mix_cur', mix_cur, 'mix_prev', mix_prev,
            'variety_cur', analytics.variety(mix_cur),
            'variety_prev', analytics.variety(mix_prev),
            'variety_beats', (select round(100.0 * count(*) filter (where v < analytics.variety(mix_cur)) / nullif(count(*), 0), 0) from ranked),
            'variety_grain', grain,
            'micro_cur', (select count(distinct mm.name) from art a join analytics.mv_artist_micro mm using (artist_key) where a.cur > 0),
            'micro_prev', (select count(distinct mm.name) from art a join analytics.mv_artist_micro mm using (artist_key) where a.prev > 0),
            'ever_total', (select sum(plays) from ever),
            'groups', (select jsonb_agg(jsonb_build_object(
                           'group', gr.g,
                           'ever', e.plays,
                           'peak', case when pk.q is null then null else jsonb_build_object('quarter', pk.q, 'pct', pk.pct) end,
                           'artists', coalesce(ta.artists, '[]'),
                           'riser', case when rs.name is null then null else jsonb_build_object('name', rs.name, 'delta', rs.delta) end,
                           'micro', coalesce(mi.tags, '[]')
                       ) order by gr.o)
                         from groups gr
                         left join ever e on e.g = gr.g
                         left join peak pk on pk.g = gr.g
                         left join top_art ta on ta.g = gr.g
                         left join riser rs on rs.g = gr.g
                         left join micro mi on mi.g = gr.g)
        )
    );
end $$;

-- ---------------------------------------------------------------------
-- Microgéneros del periodo, con su puesto en el periodo anterior
-- ---------------------------------------------------------------------
create function analytics.microgenres(p_period text, p_anchor date, p_now timestamptz default now(), p_limit int default 12)
returns table (name text, plays bigint, rank int, prev_rank int)
language sql stable as $$
    with r as (select * from analytics.genre_range(p_period, p_anchor, p_now)),
    cur as (
        select mm.name, sum(d.plays)::bigint as plays, max(d.last_played) as lp
          from analytics.mv_daily_artist d, r
          join analytics.mv_artist_micro mm on true
         where mm.artist_key = d.artist_key and d.local_date between r.cur_from and r.cur_to
         group by mm.name
    ),
    prev as (
        select mm.name, rank() over (order by sum(d.plays) desc)::int as rk
          from analytics.mv_daily_artist d, r
          join analytics.mv_artist_micro mm on true
         where mm.artist_key = d.artist_key and d.local_date between r.prev_from and r.prev_to
         group by mm.name
    )
    select c.name, c.plays, (row_number() over (order by c.plays desc, c.lp desc))::int, p.rk
      from cur c left join prev p using (name)
     order by c.plays desc, c.lp desc
     limit p_limit
$$;

-- ---------------------------------------------------------------------
-- Tu día en géneros: escuchas por franja del Reloj y macrogénero
-- ---------------------------------------------------------------------
create function analytics.genre_franjas(p_period text, p_anchor date, p_now timestamptz default now())
returns table (franja smallint, macro text, plays bigint)
language sql stable as $$
    select f.franja, f.macro, sum(f.plays)::bigint
      from analytics.mv_daily_franja_macro f, analytics.genre_range(p_period, p_anchor, p_now) r
     where f.local_date between r.cur_from and r.cur_to
     group by 1, 2
     order by 1, 2
$$;

-- ---------------------------------------------------------------------
-- Río: escuchas por trimestre y grupo desde el primer trimestre con datos
-- ---------------------------------------------------------------------
create function analytics.genre_river(p_today date)
returns table (quarter date, grp text, plays bigint)
language sql stable as $$
    select date_trunc('quarter', local_date)::date, analytics.macro_group(macro), sum(plays)::bigint
      from analytics.mv_daily_macro
     where local_date <= p_today
     group by 1, 2
     order by 1, 2
$$;

-- ---------------------------------------------------------------------
-- API (solo la dueña)
-- ---------------------------------------------------------------------
create function public.api_genre_overview(p_period text, p_anchor date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return analytics.genre_overview(p_period, p_anchor);
end $$;

create function public.api_microgenres(p_period text, p_anchor date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select coalesce(jsonb_agg(to_jsonb(x)), '[]'::jsonb) from analytics.microgenres(p_period, p_anchor) x);
end $$;

create function public.api_genre_franjas(p_period text, p_anchor date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select coalesce(jsonb_agg(to_jsonb(x)), '[]'::jsonb) from analytics.genre_franjas(p_period, p_anchor) x);
end $$;

create function public.api_genre_river(p_today date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select coalesce(jsonb_agg(to_jsonb(x)), '[]'::jsonb) from analytics.genre_river(p_today) x);
end $$;

revoke all on all tables in schema analytics from public;
revoke execute on all functions in schema analytics from public;
revoke execute on function public.api_genre_overview(text, date), public.api_microgenres(text, date),
       public.api_genre_franjas(text, date), public.api_genre_river(date) from public;
do $$
begin
    if exists (select 1 from pg_roles where rolname = 'authenticated') then
        execute 'grant execute on function public.api_genre_overview(text, date), public.api_microgenres(text, date),
                 public.api_genre_franjas(text, date), public.api_genre_river(date) to authenticated';
        execute 'revoke execute on function public.api_genre_overview(text, date), public.api_microgenres(text, date),
                 public.api_genre_franjas(text, date), public.api_genre_river(date) from anon';
    end if;
end $$;
