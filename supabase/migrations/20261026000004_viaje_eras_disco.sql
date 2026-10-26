-- =====================================================================
-- Sona · Migración 0024 · Viaje: eras como discografía y «el que más crece»
-- =====================================================================
-- Decisiones del 26/10:
-- * Si el nombre de una era repite el de la anterior, se usa el artista que
--   más crece frente a ella, pero solo entre los que YA sonaban en la era
--   anterior (un recién llegado no «crece») y entre los 3 que definen la era
--   (los que se muestran). Sin este último filtro ganaría Ethel Cain (del
--   0,3 % al 2,1 %, nº 5 de la era), que no aparece en la tarjeta. La tercera
--   era pasa de «Pop con Fred again..» a «Pop con Charli xcx».
-- * Cada era se muestra como un disco: devuelve también sus 4 álbumes más
--   escuchados (la portada en mosaico) y sus 3 canciones más escuchadas.
-- Solo cambia la función y se recalcula mv_eras: no toca datos.
-- =====================================================================

create or replace function analytics.eras(p_today date)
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
    albums  jsonb;               -- los 4 álbumes más escuchados (la «portada» de la era)
    tracks  jsonb;               -- sus 3 canciones más escuchadas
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
                select t ->> 'name' into grower
                  from jsonb_array_elements(top3) t
                 where p_share ? (t ->> 'artist_key')          -- tiene que haber sonado ya en la era anterior
                 order by (t ->> 'share')::numeric - (p_share ->> (t ->> 'artist_key'))::numeric desc
                 limit 1;
                if grower is not null then e_name := label || ' con ' || grower; end if;
            end if;
        end if;

        select jsonb_agg(jsonb_build_object('album_group', a.album_group, 'name', ai.name, 'artist_name', ai.artist_name,
                                            'cover', coalesce(ai.cover_md, ai.cover_url)) order by a.plays desc)
          into albums
          from (select album_group, sum(plays) as plays from analytics.mv_daily_album
                 where local_date between e_from and e_to group by album_group order by sum(plays) desc limit 4) a
          join analytics.mv_album_info ai using (album_group);

        select jsonb_agg(jsonb_build_object('track_key', t.track_key, 'name', ti.name, 'artist_name', ti.artist_name,
                                            'plays', t.plays) order by t.plays desc)
          into tracks
          from (select track_key, sum(plays)::int as plays from analytics.mv_daily_track
                 where local_date between e_from and e_to group by track_key order by sum(plays) desc, track_key limit 3) t
          join analytics.mv_track_info ti using (track_key);

        result := result || jsonb_build_object(
            'name', e_name, 'group', e_group, 'group_pct', round(e_gpct, 0),
            'from', e_from, 'to', case when i > n then null else e_to end,
            'semesters', i - eras[j], 'plays', e_tot, 'artists', top3,
            'albums', coalesce(albums, '[]'), 'tracks', coalesce(tracks, '[]'));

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

refresh materialized view analytics.mv_eras;
