-- =====================================================================
-- Sona · Migración 0021 · Descubrir: «Se quedaron» con la regla nueva
-- =====================================================================
-- Antes: % de TODO lo descubierto hace 3 meses con alguna escucha en 30 días
-- (salía 0 % porque casi todo sonó una sola vez de rebote). Ahora (decisión
-- 26/10/2026): solo los descubiertos que volviste a poner otro día (≥ 2 días
-- distintos), y "siguen sonando" = alguna escucha en los últimos 60 días.
-- Julio de 2026: antes 0 de 39 (0 %); ahora 1 de 5 (20 %).
-- Solo cambia una función.
-- =====================================================================

create or replace function analytics.discovery_kpis(p_period text, p_anchor date, p_now timestamptz default now())
returns jsonb
language plpgsql stable as $$
declare
    b        record;
    prev_end date;
    prev_beg date;
    upto     date;
    cohort   date;
    yr       int;
begin
    select * into b from analytics.period_bounds(p_period, p_anchor, p_now);
    prev_beg := (b.prev_from at time zone 'Europe/Madrid')::date;
    prev_end := ((b.prev_to - interval '1 second') at time zone 'Europe/Madrid')::date;   -- tramo equivalente
    upto := least(b.last_day, (p_now at time zone 'Europe/Madrid')::date);
    cohort := (date_trunc('month', upto) - interval '3 months')::date;
    yr := extract(year from b.first_day)::int;
    return (
        with disc as (
            select f.key::bigint as artist_key, (f.first_played at time zone 'Europe/Madrid')::date as first_day
              from analytics.mv_first_play f
             where f.entity = 'artist' and f.first_played >= analytics.discovery_start()
        ),
        cur as (
            select sum(d.plays) as n, sum(d.plays) filter (where x.first_day >= b.first_day) as to_new
              from analytics.mv_daily_artist d left join disc x using (artist_key)
             where d.local_date between b.first_day and b.last_day
        ),
        prv as (
            select sum(d.plays) as n, sum(d.plays) filter (where x.first_day >= prev_beg) as to_new
              from analytics.mv_daily_artist d left join disc x using (artist_key)
             where d.local_date between prev_beg and prev_end
        ),
        coh as (
            -- Solo cuentan los que volviste a poner otro día (≥ 2 días distintos):
            -- lo que sonó una vez de rebote (playlist, reproducción automática) no es
            -- un descubrimiento "de verdad". Siguen sonando = alguna escucha en 60 días.
            select count(*) as n_all,
                   count(*) filter (where c.days >= 2) as n,
                   count(*) filter (where c.days >= 2 and exists (
                       select 1 from analytics.mv_daily_artist y
                        where y.artist_key = c.artist_key and y.local_date > upto - 60 and y.local_date <= upto)) as stayed
              from (select x.*, (select count(*) from analytics.mv_daily_artist y
                                  where y.artist_key = x.artist_key and y.local_date <= upto) as days
                      from disc x
                     where x.first_day >= cohort and x.first_day < (cohort + interval '1 month')::date) c
        )
        select jsonb_build_object(
            'new_cur', (select count(*) from analytics.mv_first_play f where f.entity = 'artist'
                          and f.first_played >= greatest(b.cur_from, analytics.discovery_start()) and f.first_played < b.cur_to),
            'new_prev', (select count(*) from analytics.mv_first_play f where f.entity = 'artist'
                          and f.first_played >= greatest(b.prev_from, analytics.discovery_start()) and f.first_played < b.prev_to),
            'share_new_cur', (select round(100.0 * to_new / nullif(n, 0), 0) from cur),
            'share_new_prev', (select round(100.0 * to_new / nullif(n, 0), 0) from prv),
            'cohort_month', cohort,
            'cohort_n', (select n from coh),
            'cohort_all', (select n_all from coh),
            'cohort_stayed_pct', (select round(100.0 * stayed / nullif(n, 0), 0) from coh),
            'mainstream_cur', analytics.mainstream_score(b.first_day, b.last_day),
            'mainstream_prev_year', analytics.mainstream_score(make_date(yr - 1, 1, 1), make_date(yr - 1, 12, 31)),
            'prev_year', yr - 1
        )
    );
end $$;

