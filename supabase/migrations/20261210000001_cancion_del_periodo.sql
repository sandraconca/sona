-- «Canción del mes» y «Canción del año» en el Resumen (decisión del 10/12/2026).
--
-- La Obsesión de la semana mira los 7 días que terminan con el periodo: con
-- Mes o Año solo veía su última semana y a menudo salía «Ninguna canción en
-- bucle». Para Mes y Año, el panel muestra la nº 1 de Tops → Canciones del
-- periodo (mismo orden: escuchas → minutos → la más reciente). Día y Semana
-- siguen con la obsesión.
--
-- Solo crea funciones: no toca datos ni vistas.
create function analytics.period_song(p_period text, p_anchor date, p_now timestamptz default now())
returns jsonb
language plpgsql stable as $$
declare
    b     record;
    t     record;
    unit  text;
begin
    if p_period not in ('month', 'year') then
        raise exception 'Periodo no válido: % (usa month o year)', p_period using errcode = '22023';
    end if;
    select * into b from analytics.period_bounds(p_period, p_anchor, p_now);
    -- Una sola pasada por el periodo: el nº 1 (mismo orden que Tops, _ranked) y
    -- el total de escuchas. No se usa top(), que también calcula el periodo
    -- anterior y alarga la primera consulta con la base «en frío».
    select r.key, r.plays, r.minutes, sum(r.plays) over () as total
      into t
      from analytics._ranked('track', b.cur_from, b.cur_to) r
     order by r.rank
     limit 1;
    if t.key is null then
        return null;                      -- nada escuchado en el periodo
    end if;
    -- Minigráfica: escuchas por mes (Año) o por semana de lunes a domingo (Mes),
    -- hasta hoy si el periodo está en curso
    unit := case p_period when 'year' then 'month' else 'week' end;

    return (
        with plays as (
            select s.local_date
              from analytics.mv_scrobble s
             where s.track_key = t.key::bigint
               and s.played_at_utc >= b.cur_from and s.played_at_utc < b.cur_to
        ),
        buckets as (
            select g::date as inicio
              from generate_series(date_trunc(unit, b.first_day::timestamp), b.last_day::timestamp,
                                   ('1 ' || unit)::interval) g
        ),
        counts as (
            select bk.inicio,
                   greatest(bk.inicio, b.first_day) as desde,
                   least((bk.inicio + ('1 ' || unit)::interval)::date - 1, b.last_day) as hasta,
                   count(p.local_date)::int as escuchas
              from buckets bk
              left join plays p on date_trunc(unit, p.local_date::timestamp)::date = bk.inicio
             group by bk.inicio
        )
        select jsonb_build_object(
                   'period', p_period,
                   'is_current', b.is_current,
                   'track_key', t.key::bigint,
                   'name', ti.name,
                   'artist_name', ti.artist_name,
                   'album_name', ti.album_name,
                   'cover_url', ti.cover_url,
                   'cover_md', ti.cover_md,
                   'plays', t.plays,
                   'minutes', round(t.minutes, 1),
                   'total_plays', t.total,
                   'share', round(100.0 * t.plays / nullif(t.total, 0), 1),
                   'days', (select count(distinct local_date) from plays),
                   'days_total', b.last_day - b.first_day + 1,
                   'buckets', (select jsonb_agg(jsonb_build_object('desde', c.desde, 'hasta', c.hasta,
                                                                   'escuchas', c.escuchas) order by c.inicio)
                                 from counts c))
          from analytics.mv_track_info ti
         where ti.track_key = t.key::bigint
    );
end $$;
revoke execute on function analytics.period_song(text, date, timestamptz) from public;

create function public.api_period_song(p_period text, p_anchor date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return analytics.period_song(p_period, p_anchor);
end $$;

revoke execute on function public.api_period_song(text, date) from public;
do $$
begin
    if exists (select 1 from pg_roles where rolname = 'authenticated') then
        execute 'grant execute on function public.api_period_song(text, date) to authenticated';
        execute 'revoke execute on function public.api_period_song(text, date) from anon';
    end if;
end $$;
