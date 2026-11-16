-- =====================================================================
-- Sona · Migración · Fase 6 · Playlists de tus eras
-- =====================================================================
-- Decisiones (16/11/2026):
-- * Una playlist por cada era de Viaje en el tiempo (mv_eras) con sus 50
--   canciones más escuchadas dentro de la era, en el orden de Tops: escuchas,
--   minutos, escucha más reciente y, por último, la clave de la pista. Sin
--   límite de canciones por artista.
-- * Nombre: los años de la era, «2017-2019». La era abierta (la actual) llega
--   hasta el año en curso; si empieza y acaba el mismo año, solo ese año.
-- * Ninguna se congela: la era actual sigue cambiando y se guarda con «Guardar
--   cambios» cuando la propietaria quiera. Como las mensuales, nada se crea ni
--   se actualiza solo y la playlist se crea privada.
-- * Cada playlist se identifica por la fecha de inicio de su era
--   (spotify_playlist_created.period). Las eras se recalculan con cada
--   refresco; si el inicio de una era cambiara, su playlist ya no se mostraría
--   junto a la era (sigue en Spotify y en la tabla).
-- Amplía la comprobación de «kind» en dos tablas (sin tocar sus filas) y añade
-- funciones nuevas: no modifica datos ni las funciones de las mensuales.
-- =====================================================================

alter table public.spotify_playlist_created drop constraint spotify_playlist_created_kind_check;
alter table public.spotify_playlist_created add constraint spotify_playlist_created_kind_check
    check (kind in ('obsesiones_mensuales', 'eras'));
alter table public.playlist_job drop constraint playlist_job_kind_check;
alter table public.playlist_job add constraint playlist_job_kind_check
    check (kind in ('obsesiones_mensuales', 'eras'));

-- ---------------------------------------------------------------------
-- Las eras vigentes (las de Viaje en el tiempo), una fila por era
-- ---------------------------------------------------------------------
create function analytics.era_list()
returns table (era_from date, era_to date, era_name text, is_open boolean)
language sql stable as $$
    select (e ->> 'from')::date, (e ->> 'to')::date, e ->> 'name', (e ->> 'to') is null
      from analytics.mv_eras m
     cross join lateral jsonb_array_elements(coalesce(m.data, '[]')) e
$$;

-- Nombre de la playlist: «2017-2019»; la era abierta llega hasta el año en curso
create function analytics.era_playlist_name(p_from date, p_to date)
returns text
language sql stable as $$
    select case when y1 = y2 then y1::text else y1 || '-' || y2 end
      from (select extract(year from p_from)::int as y1,
                   extract(year from coalesce(p_to, (now() at time zone 'Europe/Madrid')::date))::int as y2) y
$$;

-- Las 50 canciones más escuchadas de la era que empieza en p_from
create function analytics.era_selection(p_from date)
returns table (rank int, track_key bigint, plays int, minutes numeric, last_played timestamptz)
language sql stable as $$
    select (row_number() over (order by sum(d.plays) desc, coalesce(sum(d.minutes), 0) desc, max(d.last_played) desc,
                                     d.track_key))::int,
           d.track_key, sum(d.plays)::int, round(coalesce(sum(d.minutes), 0), 2), max(d.last_played)
      from analytics.era_list() e
      join analytics.mv_daily_track d
        on d.local_date >= e.era_from and (e.era_to is null or d.local_date <= e.era_to)
     where e.era_from = p_from
     group by d.track_key
     order by 1
     limit 50
$$;

revoke execute on function analytics.era_list(), analytics.era_playlist_name(date, date),
       analytics.era_selection(date) from public;

-- ---------------------------------------------------------------------
-- Encolar una petición para el servicio de ingesta (común a cualquier tipo).
-- Solo la usan otras funciones de la API: no se expone a la web.
-- ---------------------------------------------------------------------
create function public._sona_playlist_enqueue(p_kind text, p_period date, p_action text, p_allow_incomplete boolean)
returns jsonb
language plpgsql volatile security definer set search_path = '' as $$
declare
    job_id bigint;
    url    text;
    token  text;
begin
    -- Dos pestañas a la vez comparten la misma petición. El bloqueo dura
    -- únicamente esta transacción; no espera a las llamadas de Spotify.
    perform pg_advisory_xact_lock(hashtextextended('sona-playlist:' || p_kind || ':' || p_period::text, 0));
    select id into job_id from public.playlist_job
     where kind = p_kind and period = p_period and status in ('queued', 'running')
       and created_at > now() - interval '3 minutes'
     order by created_at desc limit 1;
    if job_id is not null then
        return jsonb_build_object('job_id', job_id, 'reused', true);
    end if;

    select decrypted_secret into url from vault.decrypted_secrets where name = 'sona_sync_url';
    select decrypted_secret into token from vault.decrypted_secrets where name = 'sona_sync_token';
    if url is null or token is null then
        raise exception 'El servicio de ingesta no está configurado' using errcode = '55000';
    end if;

    insert into public.playlist_job (kind, period, action, allow_incomplete)
    values (p_kind, p_period, p_action, coalesce(p_allow_incomplete, false))
    returning id into job_id;
    -- pg_net envía la petición al confirmar la transacción (asíncrona)
    perform net.http_post(
        url := replace(url, '/api/sync', '/api/playlist'),
        headers := jsonb_build_object('Content-Type', 'application/json', 'Authorization', 'Bearer ' || token),
        body := jsonb_build_object('job_id', job_id),
        timeout_milliseconds := 120000
    );
    return jsonb_build_object('job_id', job_id, 'reused', false);
end $$;
revoke execute on function public._sona_playlist_enqueue(text, date, text, boolean) from public;

-- ---------------------------------------------------------------------
-- API de la web
-- ---------------------------------------------------------------------

-- Todas las eras con su selección, su playlist (si existe) y peticiones en curso
create function public.api_era_playlists() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return coalesce((
        select jsonb_agg(jsonb_build_object(
                   'era_from', e.era_from,
                   'era_to', e.era_to,
                   'era_name', e.era_name,
                   'is_open', e.is_open,
                   'name', analytics.era_playlist_name(e.era_from, e.era_to),
                   'tracks', (
                       select coalesce(jsonb_agg(jsonb_build_object(
                                  'rank', s.rank, 'track_key', s.track_key, 'plays', s.plays, 'minutes', s.minutes,
                                  'last_played', s.last_played, 'name', ti.name, 'artist_name', ti.artist_name,
                                  'album_name', ti.album_name, 'cover', coalesce(ti.cover_md, ti.cover_url, ti.cover_sm),
                                  'spotify_track_id', d.spotify_track_id
                              ) order by s.rank), '[]')
                         from analytics.era_selection(e.era_from) s
                         join analytics.mv_track_info ti using (track_key)
                         join public.dim_track d using (track_key)),
                   'playlist', (select to_jsonb(p) from public.spotify_playlist_created p
                                 where p.kind = 'eras' and p.period = e.era_from),
                   'last_check', (select jsonb_build_object('id', j.id, 'finished_at', j.finished_at, 'result', j.result)
                                    from public.playlist_job j
                                   where j.kind = 'eras' and j.period = e.era_from and j.action = 'check' and j.status = 'done'
                                   order by j.created_at desc limit 1),
                   'active_job', (select jsonb_build_object('id', j.id, 'action', j.action, 'status', j.status)
                                    from public.playlist_job j
                                   where j.kind = 'eras' and j.period = e.era_from
                                     and j.status in ('queued', 'running') and j.created_at > now() - interval '3 minutes'
                                   order by j.created_at desc limit 1)
               ) order by e.era_from)
          from analytics.era_list() e
    ), '[]');
end $$;

-- Comprobar en Spotify o guardar la playlist de una era (por su fecha de inicio)
create function public.api_era_playlist_request(p_from date, p_action text, p_allow_incomplete boolean default false)
returns jsonb
language plpgsql volatile security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    if p_action is null or p_action not in ('check', 'create') then
        raise exception 'Acción no válida' using errcode = '22023';
    end if;
    if p_from is null or not exists (select 1 from analytics.era_list() where era_from = p_from) then
        raise exception 'Esa era ha cambiado: recarga la página' using errcode = '22023';
    end if;
    if not exists (select 1 from analytics.era_selection(p_from)) then
        raise exception 'Esa era no tiene canciones para guardar' using errcode = '22023';
    end if;
    return public._sona_playlist_enqueue('eras', p_from, p_action, p_allow_incomplete);
end $$;

revoke execute on function public.api_era_playlists(), public.api_era_playlist_request(date, text, boolean) from public;
do $$
begin
    if exists (select 1 from pg_roles where rolname = 'authenticated') then
        execute 'grant execute on function public.api_era_playlists(), public.api_era_playlist_request(date, text, boolean)
                 to authenticated';
        execute 'revoke execute on function public.api_era_playlists(), public.api_era_playlist_request(date, text, boolean)
                 from anon';
        execute 'revoke execute on function public._sona_playlist_enqueue(text, date, text, boolean) from anon, authenticated';
    end if;
end $$;
