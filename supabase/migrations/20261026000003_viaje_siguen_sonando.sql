-- =====================================================================
-- Sona · Migración 0023 · Viaje: «siguen sonando» con un mínimo de escuchas
-- =====================================================================
-- Con «alguna escucha este año» casi todos los artistas top de cada año
-- «seguían sonando» (20 de 20 desde 2020): una sola escucha suelta en aleatorio
-- bastaba. Ahora:
-- * años pasados: 10 escuchas o más en lo que va de año;
-- * año en curso: 5 escuchas o más en los últimos 90 días.
-- Solo cambia la función: no toca datos.
-- =====================================================================

create or replace function analytics.years_overview(p_today date)
returns jsonb
language sql stable as $$
    with now_artists as (                             -- siguen sonando: ≥ 10 escuchas en lo que va de año
        select artist_key from analytics.mv_daily_artist
         where local_date between make_date(extract(year from p_today)::int, 1, 1) and p_today
         group by artist_key having sum(plays) >= 10
    ),
    recent_artists as (                               -- en el año en curso: ≥ 5 escuchas en 90 días
        select artist_key from analytics.mv_daily_artist
         where local_date between p_today - 89 and p_today
         group by artist_key having sum(plays) >= 5
    ),
    survivors as (
        select ay.y, count(*)::int as top_n,
               count(*) filter (where case when ay.y = extract(year from p_today)::int
                                           then ay.artist_key in (select artist_key from recent_artists)
                                           else ay.artist_key in (select artist_key from now_artists) end)::int as alive
          from analytics.mv_artist_year ay
         where ay.rank <= 20
         group by ay.y
    )
    select coalesce(jsonb_agg(s.data || jsonb_build_object('top20', sv.top_n, 'top20_alive', sv.alive) order by s.y), '[]')
      from analytics.mv_year_summary s
      left join survivors sv using (y)
     where s.y <= extract(year from p_today)::int
$$;
