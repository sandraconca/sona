-- =====================================================================
-- Sona · Migración 0022 · Pantalla 07 Viaje en el tiempo (Fase 5)
-- =====================================================================
-- Definiciones (aprobadas el 25/10/2026):
-- * Tal día como hoy = la canción más escuchada en la misma fecha de cada año
--   anterior (29/2 → 28/2), en su semana (lunes–domingo) o en su mes.
-- * Tu año = escuchas, artistas, descubrimientos (desde 2018), nº 1 de artista,
--   canción y álbum, reparto por grupo de géneros y cuántos de los 20 artistas
--   top de ese año siguen sonando este año. La frase de cada año se escribe
--   en la web (web/src/lib/viaje.ts) a partir de estos datos.
-- * Eras = semestres agrupados (regla v3, 25/10):
--     1. Cada semestre tiene un grupo dominante (sin contar «Resto»).
--     2. Un semestre suelto entre dos vecinos iguales, con margen < 10 pts,
--        toma el grupo de los vecinos.
--     3. Se corta cuando cambia el grupo dominante o cuando cambia el artista
--        nº 1 de forma duradera (el nuevo nº 1 lo es también el semestre
--        siguiente).
--     4. Mínimo 2 semestres: una era de un solo semestre se une a la anterior
--        (la primera, a la siguiente); el semestre en curso, a la última.
--   Nombre: «<Género> con <artista nº 1>»; «Vuelta al <género>» si ese género
--   ya tuvo una era antes (y la anterior es de otro); si el nombre repite el de
--   la era anterior, el artista que más crece frente a ella.
-- * Año de lanzamiento = el más antiguo del grupo de álbum (la edición
--   original, no la remasterización), según Spotify. Nostalgia = escuchas de
--   música salida hace más de 10 años respecto al año en que la escuchaste.
-- * Hitos = qué sonaba en la escucha nº 1, 1.000, 10.000, 25.000 y cada
--   25.000; el siguiente se proyecta al ritmo de los últimos 90 días.
-- Crea una vista materializada derivada (mv_release_year) y funciones: no
-- toca datos.
-- =====================================================================

-- Grupo de color de un macrogénero (el mismo reparto que web/src/lib/genres.ts)
create function analytics.macro_group(p_macro text) returns text
language sql immutable as $$
    select case p_macro
        when 'Indie y alternativa' then 'indie'
        when 'Pop' then 'pop'
        when 'Electrónica y baile' then 'electronica'
        when 'Folk, country y cantautor' then 'folk'
        when 'Rock y punk' then 'rock'
        when 'Latina, urbana y flamenco' then 'latina'
        else 'resto' end
$$;

-- Escuchas por año de escucha y año de lanzamiento (0 = sin fecha)
create materialized view analytics.mv_release_year as
with g as (
    select album_group, min(extract(year from release_date))::int as release_year
      from public.dim_album
     where release_date >= date '1900-01-01' and album_group is not null
     group by 1
)
select extract(year from s.local_date)::int as y, coalesce(g.release_year, 0) as release_year, count(*)::int as plays
  from analytics.mv_scrobble s
  left join g using (album_group)
 group by 1, 2;
create unique index on analytics.mv_release_year (y, release_year);

-- ---------------------------------------------------------------------
-- Cabecera: todo tu historial
-- ---------------------------------------------------------------------
create function analytics.history_totals(p_now timestamptz default now())
returns jsonb
language sql stable as $$
    select jsonb_build_object(
        'first_played', (select min(played_at_utc) from analytics.mv_scrobble),
        'plays', (select count(*) from analytics.mv_scrobble),
        'artists', (select count(*) from analytics.mv_first_play where entity = 'artist'),
        'best_streak', s.best_len, 'best_from', s.best_from, 'best_to', s.best_to
    )
      from analytics.streaks(p_now) s
$$;

-- ---------------------------------------------------------------------
-- Tal día como hoy: la canción nº 1 de esa fecha (o semana, o mes) en cada
-- año anterior. Un año sin escuchas ese día sale con track_key nulo.
-- ---------------------------------------------------------------------
create function analytics.on_this_day(p_today date, p_scope text)
returns jsonb
language sql stable as $$
    with fp as (select min(local_date) as d from analytics.mv_daily_track),
    years as (
        select y, (p_today - make_interval(years => extract(year from p_today)::int - y))::date as d
          from fp, generate_series(extract(year from fp.d)::int, extract(year from p_today)::int - 1) y
    ),
    ranges as (
        select y, d,
               case p_scope when 'semana' then date_trunc('week', d)::date
                            when 'mes' then date_trunc('month', d)::date else d end as f,
               case p_scope when 'semana' then (date_trunc('week', d) + interval '6 days')::date
                            when 'mes' then (date_trunc('month', d) + interval '1 month - 1 day')::date else d end as t
          from years
    )
    select coalesce(jsonb_agg(jsonb_build_object(
               'year', r.y, 'date', r.d, 'from', r.f, 'to', r.t,
               'track_key', top.track_key, 'name', ti.name, 'artist_name', ti.artist_name, 'album_name', ti.album_name,
               'cover_url', coalesce(ti.cover_sm, ti.cover_md, ti.cover_url), 'plays', top.plays
           ) order by r.y desc), '[]'::jsonb)
      from ranges r
      cross join fp
      left join lateral (
          select dt.track_key, sum(dt.plays)::int as plays
            from analytics.mv_daily_track dt
           where dt.local_date between r.f and r.t
           group by dt.track_key
           order by sum(dt.plays) desc, max(dt.last_played) desc
           limit 1
      ) top on true
      left join analytics.mv_track_info ti on ti.track_key = top.track_key
     where r.t >= fp.d                               -- antes de tu primera escucha no hay nada que contar
$$;

-- ---------------------------------------------------------------------
-- Tus años: un resumen por año natural. Se materializa (calcularlo en cada
-- visita costaba ~900 ms); lo único que depende de hoy, cuántos de los 20
-- artistas top siguen sonando, se añade en years_overview.
-- ---------------------------------------------------------------------
create materialized view analytics.mv_year_summary as
    with yr as (
        select y, sum(plays)::int as plays, count(*)::int as artists from analytics.mv_artist_year group by y
    ),
    disc as (
        select extract(year from first_played at time zone 'Europe/Madrid')::int as y, count(*)::int as n
          from analytics.mv_first_play
         where entity = 'artist' and first_played >= analytics.discovery_start()
         group by 1
    ),
    span as (
        select extract(year from local_date)::int as y, min(local_date) as first_day, max(local_date) as last_day
          from analytics.mv_daily_hour group by 1
    ),
    top_artist as (
        select distinct on (ay.y) ay.y, ay.artist_key, ay.plays, ai.name, coalesce(ai.image_md, ai.image_url) as image, ai.has_photo
          from analytics.mv_artist_year ay join analytics.mv_artist_info ai using (artist_key)
         order by ay.y, ay.plays desc, ay.artist_key
    ),
    track_year as (
        select extract(year from local_date)::int as y, track_key, sum(plays)::int as plays, max(last_played) as last_played
          from analytics.mv_daily_track group by 1, 2
    ),
    top_track as (
        select distinct on (t.y) t.y, t.track_key, t.plays, ti.name, ti.artist_name, ti.album_name,
               coalesce(ti.cover_md, ti.cover_url) as cover
          from track_year t join analytics.mv_track_info ti using (track_key)
         order by t.y, t.plays desc, t.last_played desc
    ),
    top_album as (
        select distinct on (a.y) a.y, a.album_group, a.plays, ai.name, ai.artist_name, coalesce(ai.cover_md, ai.cover_url) as cover
          from (select extract(year from local_date)::int as y, album_group, sum(plays)::int as plays, max(last_played) as lp
                  from analytics.mv_daily_album group by 1, 2) a
          join analytics.mv_album_info ai using (album_group)
         order by a.y, a.plays desc, a.lp desc
    ),
    mix as (
        select y, jsonb_object_agg(g, plays) as mix
          from (select extract(year from local_date)::int as y, analytics.macro_group(macro) as g, sum(plays)::int as plays
                  from analytics.mv_daily_macro group by 1, 2) z
         group by y
    ),
    best_day as (
        select distinct on (y) y, local_date, plays
          from (select extract(year from local_date)::int as y, local_date, sum(plays)::int as plays
                  from analytics.mv_daily_hour group by local_date) z
         order by y, plays desc, local_date
    ),
    song_day as (                                     -- la canción que más veces pusiste en un solo día
        select distinct on (extract(year from dt.local_date)) extract(year from dt.local_date)::int as y,
               dt.local_date, dt.plays::int as plays, ti.name, ti.artist_name
          from analytics.mv_daily_track dt join analytics.mv_track_info ti using (track_key)
         order by extract(year from dt.local_date), dt.plays desc, dt.local_date
    )
    select yr.y, jsonb_build_object(
               'year', yr.y, 'plays', yr.plays, 'artists', yr.artists, 'discoveries', disc.n,
               'first_day', span.first_day, 'last_day', span.last_day,
               'top_artist', jsonb_build_object('artist_key', ta.artist_key, 'name', ta.name, 'plays', ta.plays,
                                                'image', ta.image, 'has_photo', ta.has_photo),
               'top_track', jsonb_build_object('track_key', tt.track_key, 'name', tt.name, 'artist_name', tt.artist_name,
                                               'album_name', tt.album_name, 'cover', tt.cover, 'plays', tt.plays),
               'top_album', case when tal.album_group is null then null else
                            jsonb_build_object('album_group', tal.album_group, 'name', tal.name, 'artist_name', tal.artist_name,
                                               'cover', tal.cover, 'plays', tal.plays) end,
               'mix', mix.mix,
               'best_day', jsonb_build_object('date', bd.local_date, 'plays', bd.plays),
               'song_day', jsonb_build_object('date', sd.local_date, 'plays', sd.plays, 'name', sd.name, 'artist_name', sd.artist_name)) as data
      from yr
      join span using (y)
      left join disc using (y)
      left join top_artist ta using (y)
      left join top_track tt using (y)
      left join top_album tal using (y)
      left join mix using (y)
      left join best_day bd using (y)
      left join song_day sd using (y);
create unique index on analytics.mv_year_summary (y);

-- Todos los años a la vez (son pocos y la frase de cada año se compara con los demás)
create function analytics.years_overview(p_today date)
returns jsonb
language sql stable as $$
    with now_artists as (                             -- quién suena este año (en el año en curso, los últimos 30 días)
        select distinct artist_key from analytics.mv_daily_artist
         where local_date between make_date(extract(year from p_today)::int, 1, 1) and p_today
    ),
    recent_artists as (
        select distinct artist_key from analytics.mv_daily_artist where local_date between p_today - 29 and p_today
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

-- ---------------------------------------------------------------------
-- Eras (regla y nombres en la cabecera)
-- ---------------------------------------------------------------------
create function analytics.eras(p_today date)
returns jsonb
language plpgsql stable as $$
declare
    starts  date[] := '{}';      -- inicio de cada semestre
    dom     text[] := '{}';      -- grupo dominante del semestre
    margin  numeric[] := '{}';   -- ventaja sobre el segundo grupo, en tanto por uno
    leader  bigint[] := '{}';    -- artista nº 1 del semestre
    n       int;
    cuts    int[];
    eras    int[];               -- semestre (índice) en que empieza cada era
    r       record;
    i       int;
    j       int;
    e_from  date;
    e_to    date;
    e_group text;
    e_name  text;
    e_tot   numeric;
    e_gpct  numeric;
    p_name  text := null;
    p_group text := null;
    seen    text[] := '{}';
    p_share jsonb := '{}';       -- cuota de cada artista en la era anterior
    shares  jsonb;
    top3    jsonb;
    grower  text;
    result  jsonb := '[]';
    label   text;
begin
    -- 1. Semestres: grupo dominante (sin «Resto»), margen y artista nº 1
    for r in
        with sem as (
            select make_date(extract(year from local_date)::int, case when extract(month from local_date) <= 6 then 1 else 7 end, 1) as s,
                   analytics.macro_group(macro) as g, sum(plays) as plays
              from analytics.mv_daily_macro where local_date <= p_today
             group by 1, 2
        ),
        ranked as (
            select s, g, plays, sum(plays) over (partition by s) as tot,
                   row_number() over (partition by s order by plays desc, g) as rn
              from sem where g <> 'resto'
        ),
        art as (
            select distinct on (s) s, artist_key
              from (select make_date(extract(year from local_date)::int, case when extract(month from local_date) <= 6 then 1 else 7 end, 1) as s,
                           artist_key, sum(plays) as plays
                      from analytics.mv_daily_artist where local_date <= p_today group by 1, 2) z
             order by s, plays desc, artist_key
        )
        select a.s, a.g, (a.plays - coalesce(b.plays, 0))::numeric / (select sum(plays) from sem where sem.s = a.s) as margin, art.artist_key
          from ranked a
          left join ranked b on b.s = a.s and b.rn = 2
          join art on art.s = a.s
         where a.rn = 1
         order by a.s
    loop
        starts := starts || r.s; dom := dom || r.g; margin := margin || r.margin; leader := leader || r.artist_key;
    end loop;
    n := coalesce(array_length(starts, 1), 0);
    if n = 0 then return '[]'; end if;

    -- 2. Semestre suelto entre dos vecinos iguales y por poco margen
    for i in 2 .. n - 1 loop
        if dom[i - 1] = dom[i + 1] and dom[i] <> dom[i - 1] and margin[i] < 0.10 then
            dom[i] := dom[i - 1];
        end if;
    end loop;

    -- 3. Cortes: cambia el grupo, o cambia el nº 1 de forma duradera
    cuts := array[1];
    for i in 2 .. n loop
        if dom[i] <> dom[i - 1] or (leader[i] <> leader[i - 1] and i < n and leader[i + 1] = leader[i]) then
            cuts := cuts || i;
        end if;
    end loop;

    -- 4. Mínimo dos semestres: las eras sueltas se unen a la anterior…
    eras := array[1];
    for j in 2 .. array_length(cuts, 1) loop
        if coalesce(cuts[j + 1], n + 1) - cuts[j] >= 2 then
            eras := eras || cuts[j];
        end if;
    end loop;
    -- … y si la primera se queda en un semestre, a la siguiente
    if array_length(eras, 1) > 1 and eras[2] - eras[1] < 2 then
        eras := array[1] || eras[3:array_length(eras, 1)];
    end if;

    -- 5. Datos y nombre de cada era
    for j in 1 .. array_length(eras, 1) loop
        e_from := starts[eras[j]];
        i := coalesce(eras[j + 1], n + 1);                          -- primer semestre de la era siguiente
        e_to := case when i > n then p_today else starts[i] - 1 end;

        select g, 100.0 * plays / sum(plays) over () , sum(plays) over ()
          into e_group, e_gpct, e_tot
          from (select analytics.macro_group(macro) as g, sum(plays) as plays
                  from analytics.mv_daily_macro where local_date between e_from and e_to group by 1) z
         order by (g = 'resto'), plays desc, g
         limit 1;

        -- Cuota de los 10 primeros artistas (bastan para el nombre) y los 3 que se muestran
        with top10 as (
            select artist_key, 100.0 * sum(plays) / e_tot as share
              from analytics.mv_daily_artist where local_date between e_from and e_to
             group by artist_key order by sum(plays) desc limit 10
        )
        select (select jsonb_object_agg(artist_key::text, share) from top10),
               (select jsonb_agg(jsonb_build_object('artist_key', t.artist_key, 'name', ai.name,
                                                    'image', coalesce(ai.image_sm, ai.image_md, ai.image_url),
                                                    'has_photo', ai.has_photo, 'share', round(t.share, 1)) order by t.share desc)
                  from (select * from top10 order by share desc limit 3) t
                  join analytics.mv_artist_info ai using (artist_key))
          into shares, top3;

        label := case e_group when 'indie' then 'Indie' when 'pop' then 'Pop' when 'electronica' then 'Electrónica'
                              when 'folk' then 'Folk' when 'rock' then 'Rock' when 'latina' then 'Música latina' end;
        if e_group = any(seen) and e_group is distinct from p_group then
            e_name := case e_group when 'electronica' then 'Vuelta a la electrónica'
                                   when 'latina' then 'Vuelta a la música latina'
                                   else 'Vuelta al ' || lower(label) end;
        else
            e_name := label || ' con ' || (top3 -> 0 ->> 'name');
            if e_name = p_name then                                 -- repetiría el nombre: el artista que más crece
                select ai.name into grower
                  from jsonb_each_text(shares) s
                  join analytics.mv_artist_info ai on ai.artist_key = s.key::bigint
                 order by s.value::numeric - coalesce((p_share ->> s.key)::numeric, 0) desc
                 limit 1;
                e_name := label || ' con ' || grower;
            end if;
        end if;

        result := result || jsonb_build_object(
            'name', e_name, 'group', e_group, 'group_pct', round(e_gpct, 0),
            'from', e_from, 'to', case when i > n then null else e_to end,
            'semesters', i - eras[j], 'plays', e_tot, 'artists', top3);

        seen := seen || e_group;
        p_group := e_group;
        p_name := e_name;
        -- Para comparar, la cuota de TODOS los artistas de esta era, no solo los 10 primeros
        select jsonb_object_agg(artist_key::text, share) into p_share
          from (select artist_key, 100.0 * sum(plays) / e_tot as share
                  from analytics.mv_daily_artist where local_date between e_from and e_to group by artist_key) z;
    end loop;
    return result;
end $$;

-- Las eras solo cambian cuando entra música nueva: se calculan en cada refresco
-- de la analítica (~300 ms) y la web lee el resultado.
create materialized view analytics.mv_eras as
select 1 as id, analytics.eras((now() at time zone 'Europe/Madrid')::date) as data;
create unique index on analytics.mv_eras (id);

-- ---------------------------------------------------------------------
-- ¿De qué año es tu música? (para un año de escucha)
-- ---------------------------------------------------------------------
create function analytics.release_years(p_year int)
returns jsonb
language sql stable as $$
    with r as (select release_year, plays from analytics.mv_release_year where y = p_year),
    known as (select release_year, plays, sum(plays) over (order by release_year) as acc, sum(plays) over () as tot
                from r where release_year > 0),
    oldest as (                                       -- la canción más antigua que escuchaste ese año
        select ti.name, ti.artist_name, g.release_year
          from analytics.mv_scrobble s
          join (select album_group, min(extract(year from release_date))::int as release_year
                  from public.dim_album where release_date >= date '1900-01-01' and album_group is not null group by 1) g
            using (album_group)
          join analytics.mv_track_info ti using (track_key)
         where s.local_date between make_date(p_year, 1, 1) and make_date(p_year, 12, 31)
         group by ti.track_key, ti.name, ti.artist_name, g.release_year
         order by g.release_year, count(*) desc
         limit 1
    )
    select jsonb_build_object(
        'year', p_year,
        'plays', (select sum(plays) from r),
        'known', (select sum(plays) from known),
        'median', (select min(release_year) from known where acc >= tot / 2.0),
        'nostalgia_pct', (select round(100.0 * sum(plays) filter (where p_year - release_year > 10) / sum(plays), 0) from known),
        'fresh_pct', (select round(100.0 * sum(plays) filter (where release_year = p_year) / sum(plays), 0) from known),
        'bins', (select coalesce(jsonb_agg(jsonb_build_object('y', release_year, 'plays', plays) order by release_year), '[]') from known),
        'oldest', (select to_jsonb(o) from oldest o)
    )
$$;

-- ---------------------------------------------------------------------
-- Hitos: qué sonaba en cada número redondo, y cuándo llegará el siguiente
-- ---------------------------------------------------------------------
create function analytics.milestones(p_now timestamptz default now())
returns jsonb
language sql stable as $$
    with tot as (select count(*)::int as n from analytics.mv_scrobble),
    marks as (
        select m from (select unnest(array[1, 1000, 10000]) as m
                       union all select generate_series(25000, (select n from tot) + 25000, 25000)) z
    ),
    hit as (
        select x.rn::int as m, x.played_at_utc, ti.name, ti.artist_name
          from (select s.played_at_utc, s.track_key, row_number() over (order by s.played_at_utc, s.scrobble_id) as rn
                  from analytics.mv_scrobble s) x
          join analytics.mv_track_info ti using (track_key)
         where x.rn in (select m from marks)
    ),
    rate as (                                         -- escuchas al día en los últimos 90 días
        select count(*) / 90.0 as per_day from analytics.mv_scrobble
         where played_at_utc >= p_now - interval '90 days' and played_at_utc < p_now
    ),
    nxt as (select min(m) as m from marks, tot where m > tot.n)
    select jsonb_build_object(
        'total', (select n from tot),
        'reached', (select coalesce(jsonb_agg(jsonb_build_object('mark', m, 'at', played_at_utc, 'name', name,
                                                                'artist_name', artist_name) order by m), '[]') from hit),
        'next', (select jsonb_build_object('mark', nxt.m, 'per_day', round(rate.per_day, 0),
                                           'eta', case when rate.per_day > 0
                                                       then (p_now + make_interval(days => ceil((nxt.m - tot.n) / rate.per_day)::int))::date end)
                   from nxt, tot, rate)
    )
$$;

-- ---------------------------------------------------------------------
-- API (solo la dueña)
-- ---------------------------------------------------------------------
create function public.api_history_totals() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return analytics.history_totals();
end $$;

create function public.api_on_this_day(p_today date, p_scope text) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return analytics.on_this_day(p_today, p_scope);
end $$;

create function public.api_years_overview(p_today date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return analytics.years_overview(p_today);
end $$;

create function public.api_eras() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select data from analytics.mv_eras);
end $$;

create function public.api_release_years(p_year int) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return analytics.release_years(p_year);
end $$;

create function public.api_milestones() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return analytics.milestones();
end $$;

revoke all on all tables in schema analytics from public;
revoke execute on all functions in schema analytics from public;
revoke execute on function public.api_history_totals(), public.api_on_this_day(date, text), public.api_years_overview(date),
       public.api_eras(), public.api_release_years(int), public.api_milestones() from public;
do $$
begin
    if exists (select 1 from pg_roles where rolname = 'authenticated') then
        execute 'grant execute on function public.api_history_totals(), public.api_on_this_day(date, text), public.api_years_overview(date),
       public.api_eras(), public.api_release_years(int), public.api_milestones() to authenticated';
        execute 'revoke execute on function public.api_history_totals(), public.api_on_this_day(date, text), public.api_years_overview(date),
       public.api_eras(), public.api_release_years(int), public.api_milestones() from anon';
    end if;
end $$;
