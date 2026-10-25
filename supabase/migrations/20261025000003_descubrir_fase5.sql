-- =====================================================================
-- Sona · Migración 0019 · Pantalla 06 Descubrir (Fase 5)
-- =====================================================================
-- Definiciones (aprobadas el 25/10/2026):
-- * Descubrimiento = primera escucha histórica de un artista. Las de julio a
--   diciembre de 2017 NO cuentan: es cuando empieza tu Last.fm y todo
--   parecería "nuevo". Constante: analytics.discovery_start().
-- * Escuchas a lo nuevo = % de las escuchas del periodo a artistas
--   descubiertos en ese mismo periodo.
-- * Se quedaron = de lo descubierto en el mes de hace 3 meses, % con alguna
--   escucha en los últimos 30 días.
-- * Índice mainstream = media, ponderada por escuchas, de los oyentes de
--   Last.fm en escala logarítmica: 1.000 oyentes = 0 y 10 millones = 100.
-- * Enganche = escuchado en 3 días distintos o más.
-- * ¿Se quedan? = cohorte de un año natural: volviste a ponerlo otro día →
--   suena el año siguiente → entró en el top 50 de algún año desde que lo
--   descubriste.
-- * Te echan de menos = ≥ 150 escuchas en total y más de 6 meses sin sonar.
-- * Han vuelto = suena en el periodo y su escucha anterior es de hace ≥ 6 meses.
-- * Joyas ocultas = ≥ 20 escuchas en los últimos 12 meses y los menos oyentes.
-- * «Llegó por» = contexto de recently-played de la primera escucha (solo
--   desde el 24/10/2026). spotify_playlist guarda el nombre de cada playlist
--   (se pide una vez); las editoriales de Spotify no se pueden leer en
--   Development Mode y quedan como «una playlist de Spotify».
-- Crea una tabla pequeña vacía (spotify_playlist), una vista materializada
-- derivada (mv_artist_year) y funciones: no toca datos.
-- =====================================================================

create table spotify_playlist (
    playlist_id text primary key,
    name        text,                         -- nulo si no se pudo leer
    status      text not null default 'done' check (status in ('done', 'not_found')),
    fetched_at  timestamptz not null default now()
);
comment on table spotify_playlist is 'Nombre de las playlists desde las que sonaron escuchas (recently-played).';
alter table spotify_playlist enable row level security;

-- period_bounds siempre devuelve UNA fila; sin decírselo, Postgres supone 1.000
-- y elige planes malos en todas las funciones que la usan.
alter function analytics.period_bounds(text, date, timestamptz) rows 1;

create function analytics.discovery_start() returns timestamptz
language sql immutable as $$ select timestamptz '2018-01-01 00:00 Europe/Madrid' $$;

-- Escuchas y puesto de cada artista en cada año natural
create materialized view analytics.mv_artist_year as
select y, artist_key, plays,
       (rank() over (partition by y order by plays desc))::int as rank
  from (select extract(year from local_date)::int as y, artist_key, sum(plays)::int as plays
          from analytics.mv_daily_artist group by 1, 2) z;
create unique index on analytics.mv_artist_year (y, artist_key);
create index on analytics.mv_artist_year (artist_key);

-- ---------------------------------------------------------------------
-- Índice mainstream: puntuación por escucha (0–100, escala logarítmica de
-- oyentes de Last.fm: 1.000 = 0, 10 millones = 100), sumada por día para que
-- la media de cualquier periodo sea inmediata.
-- ---------------------------------------------------------------------
create materialized view analytics.mv_daily_mainstream as
select s.local_date, count(*)::int as n,
       sum(least(greatest((log(greatest(a.lastfm_listeners, 1)::numeric) - 3) / 4.0, 0), 1) * 100) as score_sum
  from analytics.mv_scrobble s
  join public.dim_artist a using (artist_key)
 where a.lastfm_listeners is not null
 group by s.local_date;
create unique index on analytics.mv_daily_mainstream (local_date);

create function analytics.mainstream_score(p_from date, p_to date)
returns numeric
language sql stable as $$
    select round(sum(score_sum) / nullif(sum(n), 0), 0)
      from analytics.mv_daily_mainstream where local_date between p_from and p_to
$$;

-- ---------------------------------------------------------------------
-- Indicadores
-- ---------------------------------------------------------------------
create function analytics.discovery_kpis(p_period text, p_anchor date, p_now timestamptz default now())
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
            select count(*) as n,
                   count(*) filter (where exists (
                       select 1 from analytics.mv_daily_artist y
                        where y.artist_key = c.artist_key and y.local_date > upto - 30 and y.local_date <= upto)) as stayed
              from disc c
             where c.first_day >= cohort and c.first_day < (cohort + interval '1 month')::date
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
            'cohort_stayed_pct', (select round(100.0 * stayed / nullif(n, 0), 0) from coh),
            'mainstream_cur', analytics.mainstream_score(b.first_day, b.last_day),
            'mainstream_prev_year', analytics.mainstream_score(make_date(yr - 1, 1, 1), make_date(yr - 1, 12, 31)),
            'prev_year', yr - 1
        )
    );
end $$;

-- ---------------------------------------------------------------------
-- «Llegó por»: el contexto de la primera escucha, en palabras
-- ---------------------------------------------------------------------
create function analytics.arrival_label(p_scrobble_id bigint)
returns text
language sql stable as $$
    select case
             when r.played_at_utc is null then null                 -- sin captura (antes del 24/10/2026 o hueco)
             when r.context_type = 'playlist' then
                  coalesce('la playlist «' || p.name || '»', 'una playlist de Spotify')
             when r.context_type = 'album' then
                  coalesce('el álbum «' || (select al.name from public.dim_album al
                                             where al.spotify_album_id = split_part(r.context_uri, ':', 3) limit 1) || '»',
                           'un álbum')
             when r.context_type = 'artist' then
                  coalesce('la página de ' || (select a.name from public.dim_artist a
                                                where a.spotify_artist_id = split_part(r.context_uri, ':', 3) limit 1),
                           'la página de un artista')
             when r.context_type = 'collection' then 'tus canciones guardadas'
             else 'sin contexto de Spotify'
           end
      from (select 1) one
      left join public.spotify_recent_play r on r.scrobble_id = p_scrobble_id
      left join public.spotify_playlist p
             on r.context_type = 'playlist' and p.playlist_id = split_part(r.context_uri, ':', 3) and p.status = 'done'
$$;

-- ---------------------------------------------------------------------
-- Artistas descubiertos en el periodo
-- ---------------------------------------------------------------------
create function analytics.discoveries(p_period text, p_anchor date, p_now timestamptz default now(),
                                      p_limit int default 24)
returns table (artist_key bigint, name text, image text, image_sm text, has_photo boolean, first_day date,
               first_song text, plays bigint, days bigint, arrival text, total bigint)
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
           st.plays, st.days, analytics.arrival_label(fs.scrobble_id), count(*) over ()
      from disc d
      join stats st using (artist_key)
      join firsts fs using (artist_key)
      join analytics.mv_artist_info ai on ai.artist_key = d.artist_key
      join public.dim_track t on t.track_key = fs.track_key
     order by st.plays desc, d.first_played desc
     limit p_limit
$$;

-- ---------------------------------------------------------------------
-- Ritmo: artistas nuevos por mes (12 meses hasta el del ancla)
-- ---------------------------------------------------------------------
create function analytics.discovery_rhythm(p_anchor date)
returns table (month date, n bigint)
language sql stable as $$
    select m::date, (select count(*) from analytics.mv_first_play f
                      where f.entity = 'artist' and f.first_played >= analytics.discovery_start()
                        and f.first_played >= analytics.local_midnight(m::date)
                        and f.first_played < analytics.local_midnight((m + interval '1 month')::date))
      from generate_series(date_trunc('month', p_anchor) - interval '11 months', date_trunc('month', p_anchor), interval '1 month') m
     order by 1
$$;

-- ---------------------------------------------------------------------
-- ¿Se quedan? Cohorte de un año natural
-- ---------------------------------------------------------------------
create function analytics.discovery_cohort(p_year int)
returns jsonb
language sql stable as $$
    with d as (
        select f.key::bigint as artist_key, (f.first_played at time zone 'Europe/Madrid')::date as first_day
          from analytics.mv_first_play f
         where f.entity = 'artist' and f.first_played >= greatest(analytics.discovery_start(), analytics.local_midnight(make_date(p_year, 1, 1)))
           and f.first_played < analytics.local_midnight(make_date(p_year + 1, 1, 1))
    ),
    flags as (
        select d.artist_key, d.first_day,
               (select count(*) from analytics.mv_daily_artist x where x.artist_key = d.artist_key) >= 2 as again,
               exists (select 1 from analytics.mv_artist_year y where y.artist_key = d.artist_key and y.y = p_year + 1) as next_year,
               exists (select 1 from analytics.mv_artist_year y where y.artist_key = d.artist_key and y.y >= p_year and y.rank <= 50) as top50,
               (select y.rank from analytics.mv_artist_year y where y.artist_key = d.artist_key and y.y = p_year + 1) as rank_next
          from d
    )
    select jsonb_build_object(
        'year', p_year,
        'n', count(*),
        'again', count(*) filter (where again),
        'next_year', count(*) filter (where next_year),
        'top50', count(*) filter (where top50),
        'crushes', (select coalesce(jsonb_agg(c order by c.rank), '[]'::jsonb) from (
                       select f.artist_key, ai.name, ai.image_sm, f.first_day, f.rank_next as rank
                         from flags f join analytics.mv_artist_info ai using (artist_key)
                        where f.top50 and f.rank_next is not null
                        order by f.rank_next limit 3) c)
    ) from flags
$$;

-- ---------------------------------------------------------------------
-- Te echan de menos
-- ---------------------------------------------------------------------
create function analytics.missed_artists(p_today date, p_limit int default 5)
returns table (artist_key bigint, name text, image text, image_sm text, spotify_artist_id text,
               total bigint, last_day date, best_rank int, best_year int)
language sql stable as $$
    with a as (
        select d.artist_key, sum(d.plays) as total, max(d.local_date) as last_day
          from analytics.mv_daily_artist d
         where d.local_date <= p_today
         group by d.artist_key
        having sum(d.plays) >= 150 and max(d.local_date) < p_today - 182
    )
    select a.artist_key, ai.name, ai.image_url, ai.image_sm, da.spotify_artist_id, a.total, a.last_day,
           br.rank, br.y
      from a
      join analytics.mv_artist_info ai using (artist_key)
      join public.dim_artist da using (artist_key)
      left join lateral (select y.rank, y.y from analytics.mv_artist_year y
                          where y.artist_key = a.artist_key order by y.rank, y.y desc limit 1) br on true
     order by a.total desc
     limit p_limit
$$;

-- ---------------------------------------------------------------------
-- Han vuelto
-- ---------------------------------------------------------------------
create function analytics.returned_artists(p_period text, p_anchor date, p_now timestamptz default now(),
                                           p_limit int default 5)
returns table (artist_key bigint, name text, image text, image_sm text, gap_days int, back_day date, plays bigint)
language sql stable as $$
    with b as (select * from analytics.period_bounds(p_period, p_anchor, p_now)),
    inp as (
        select d.artist_key, min(d.local_date) as back_day, sum(d.plays) as plays
          from analytics.mv_daily_artist d, b
         where d.local_date between b.first_day and b.last_day
         group by d.artist_key
    ),
    prev as (
        select i.*, (select max(x.local_date) from analytics.mv_daily_artist x
                      where x.artist_key = i.artist_key and x.local_date < i.back_day) as before
          from inp i
    )
    select p.artist_key, ai.name, ai.image_url, ai.image_sm, (p.back_day - p.before)::int, p.back_day, p.plays
      from prev p
      join analytics.mv_artist_info ai using (artist_key)
     where p.before is not null and p.back_day - p.before >= 182
     order by p.plays desc, p.back_day - p.before desc
     limit p_limit
$$;

-- ---------------------------------------------------------------------
-- Joyas ocultas
-- ---------------------------------------------------------------------
create function analytics.hidden_gems(p_anchor date, p_limit int default 4)
returns table (artist_key bigint, name text, image text, image_sm text, listeners bigint, share_pct numeric,
               my_plays bigint, global_plays bigint)
language sql stable as $$
    with recent as (
        select d.artist_key from analytics.mv_daily_artist d
         where d.local_date > p_anchor - 365 and d.local_date <= p_anchor
         group by d.artist_key having sum(d.plays) >= 20
    ),
    mine as (
        select d.artist_key, sum(d.plays) as plays from analytics.mv_daily_artist d
         where d.artist_key in (select artist_key from recent) group by 1
    )
    select r.artist_key, ai.name, ai.image_url, ai.image_sm, da.lastfm_listeners,
           case when da.lastfm_playcount > 0 then round(100.0 * m.plays / da.lastfm_playcount, 1) end,
           m.plays, da.lastfm_playcount
      from recent r
      join mine m using (artist_key)
      join public.dim_artist da using (artist_key)
      join analytics.mv_artist_info ai using (artist_key)
     where da.lastfm_listeners is not null
     order by da.lastfm_listeners, r.artist_key
     limit p_limit
$$;

-- ---------------------------------------------------------------------
-- Capa de acceso de la web
-- ---------------------------------------------------------------------
create function public.api_discovery_kpis(p_period text, p_anchor date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return analytics.discovery_kpis(p_period, p_anchor);
end $$;

create function public.api_discoveries(p_period text, p_anchor date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select coalesce(jsonb_agg(to_jsonb(x)), '[]'::jsonb) from analytics.discoveries(p_period, p_anchor) x);
end $$;

create function public.api_discovery_rhythm(p_anchor date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select coalesce(jsonb_agg(to_jsonb(x)), '[]'::jsonb) from analytics.discovery_rhythm(p_anchor) x);
end $$;

create function public.api_discovery_cohort(p_year int) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return analytics.discovery_cohort(p_year);
end $$;

create function public.api_missed_artists(p_today date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select coalesce(jsonb_agg(to_jsonb(x)), '[]'::jsonb) from analytics.missed_artists(p_today) x);
end $$;

create function public.api_returned_artists(p_period text, p_anchor date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select coalesce(jsonb_agg(to_jsonb(x)), '[]'::jsonb) from analytics.returned_artists(p_period, p_anchor) x);
end $$;

create function public.api_hidden_gems(p_anchor date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select coalesce(jsonb_agg(to_jsonb(x)), '[]'::jsonb) from analytics.hidden_gems(p_anchor) x);
end $$;

revoke all on all tables in schema analytics from public;
revoke execute on all functions in schema analytics from public;
revoke execute on function public.api_discovery_kpis(text, date), public.api_discoveries(text, date),
       public.api_discovery_rhythm(date), public.api_discovery_cohort(int), public.api_missed_artists(date),
       public.api_returned_artists(text, date), public.api_hidden_gems(date) from public;
do $$
begin
    if exists (select 1 from pg_roles where rolname = 'authenticated') then
        execute 'grant execute on function public.api_discovery_kpis(text, date), public.api_discoveries(text, date),
                 public.api_discovery_rhythm(date), public.api_discovery_cohort(int), public.api_missed_artists(date),
                 public.api_returned_artists(text, date), public.api_hidden_gems(date) to authenticated';
        execute 'revoke execute on function public.api_discovery_kpis(text, date), public.api_discoveries(text, date),
                 public.api_discovery_rhythm(date), public.api_discovery_cohort(int), public.api_missed_artists(date),
                 public.api_returned_artists(text, date), public.api_hidden_gems(date) from anon';
    end if;
end $$;
