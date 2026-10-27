-- Obsesiones mensuales: guardar el mes actual y volver a guardar la misma
-- playlist cuando cambie. La selección definitiva se sigue congelando a las
-- 72 h; congelar no crea ni actualiza nada en Spotify automáticamente.
-- No modifica tablas ni selecciones ya congeladas.

create function analytics.monthly_playlist_selection(p_month date)
returns table (rank int, track_key bigint, plays int, minutes numeric, last_played timestamptz)
language sql stable as $$
    with m as (select date_trunc('month', p_month)::date as month)
    select o.rank::int, o.track_key, o.plays, o.minutes, o.last_played
      from public.monthly_obsession o, m
     where o.month = m.month
    union all
    select s.rank, s.track_key, s.plays, s.minutes, s.last_played
      from m cross join lateral analytics.monthly_selection(m.month) s
     where not exists (select 1 from public.monthly_obsession_month f where f.month = m.month)
$$;
revoke execute on function analytics.monthly_playlist_selection(date) from public;

create or replace function public.api_playlist_request(p_month date, p_action text, p_allow_incomplete boolean default false)
returns jsonb
language plpgsql volatile security definer set search_path = '' as $$
declare
    m      date := date_trunc('month', p_month)::date;
    job_id bigint;
    url    text;
    token  text;
begin
    perform public._sona_require_owner();
    if p_action is null or p_action not in ('check', 'create') then
        raise exception 'Acción no válida' using errcode = '22023';
    end if;
    if m is null or m > date_trunc('month', now() at time zone 'Europe/Madrid')::date then
        raise exception 'No se puede guardar un mes futuro' using errcode = '22023';
    end if;
    if not exists (select 1 from analytics.monthly_playlist_selection(m)) then
        raise exception 'Ese mes no tiene canciones para guardar' using errcode = '22023';
    end if;

    -- Dos pestañas a la vez comparten la misma petición. El bloqueo dura
    -- únicamente esta transacción; no espera a las llamadas de Spotify.
    perform pg_advisory_xact_lock(hashtextextended('sona-playlist:' || m::text, 0));
    select id into job_id from public.playlist_job
     where kind = 'obsesiones_mensuales' and period = m and status in ('queued', 'running')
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
    values ('obsesiones_mensuales', m, p_action, coalesce(p_allow_incomplete, false))
    returning id into job_id;
    perform net.http_post(
        url := replace(url, '/api/sync', '/api/playlist'),
        headers := jsonb_build_object('Content-Type', 'application/json', 'Authorization', 'Bearer ' || token),
        body := jsonb_build_object('job_id', job_id),
        timeout_milliseconds := 120000
    );
    return jsonb_build_object('job_id', job_id, 'reused', false);
end $$;
