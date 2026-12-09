-- «Ahora suena» desde Spotify (09/12/2026). Last.fm exige Pro para leer y la
-- web no tiene claves de Spotify: mismo camino que las playlists.
--
-- La web llama a api_now_playing() cada 30 s (solo con la pestaña visible).
-- Si la última petición al servicio de ingesta tiene más de 60 s, se pide otra
-- con pg_net (asíncrona, al confirmar la transacción) y se devuelve lo que ya
-- hay: la canción que Spotify dijo en la consulta anterior. El servicio la deja
-- en ingest_state.now_playing (ingest/sona_ingest/now_playing.py).
--
-- Devuelve lo que pinta la web: {nowPlaying, track, artist, album, image, playedAt}.
-- * Suena algo (visto hace menos de 3 min) → nowPlaying = true.
-- * Si no, «Última escucha»: lo más reciente entre la última canción que se vio
--   sonar en Spotify y el último scrobble guardado.
create function public.api_now_playing() returns jsonb
language plpgsql volatile security definer set search_path = '' as $$
declare
    st        jsonb;
    requested timestamptz;
    url       text;
    token     text;
    cur       jsonb;
    seen      jsonb;
    scrobble  jsonb;
begin
    perform public._sona_require_owner();

    -- Una petición por minuto como mucho, aunque haya varias pestañas abiertas
    perform pg_advisory_xact_lock(hashtextextended('sona-now-playing', 0));
    select (value->>'at')::timestamptz into requested
      from public.ingest_state where key = 'now_playing_requested';
    if requested is null or requested < now() - interval '60 seconds' then
        select decrypted_secret into url from vault.decrypted_secrets where name = 'sona_sync_url';
        select decrypted_secret into token from vault.decrypted_secrets where name = 'sona_sync_token';
        if url is not null and token is not null then
            insert into public.ingest_state (key, value)
            values ('now_playing_requested', jsonb_build_object('at', now()))
            on conflict (key) do update set value = excluded.value, updated_at = now();
            perform net.http_post(
                url := replace(url, '/api/sync', '/api/now-playing'),
                headers := jsonb_build_object('Content-Type', 'application/json', 'Authorization', 'Bearer ' || token),
                body := '{}'::jsonb,
                timeout_milliseconds := 30000
            );
        end if;
    end if;

    select value into st from public.ingest_state where key = 'now_playing';
    cur := st->'current';
    if cur is not null and jsonb_typeof(cur) = 'object' and (cur->>'is_playing')::boolean
       and (st->>'checked_at')::timestamptz > now() - interval '3 minutes' then
        return jsonb_build_object('nowPlaying', true, 'track', cur->>'track', 'artist', cur->>'artist',
                                  'album', cur->>'album', 'image', cur->>'image', 'playedAt', null);
    end if;

    seen := st->'last';
    select jsonb_build_object('nowPlaying', false, 'track', t.name, 'artist', a.name, 'album', al.name,
                              'image', coalesce(al.cover_url_md, al.cover_url, al.cover_url_sm),
                              'playedAt', f.played_at_utc)
      into scrobble
      from public.fact_scrobble f
      join public.dim_track t using (track_key)
      join public.dim_artist a on a.artist_key = f.artist_key
      left join public.dim_album al on al.album_key = f.album_key
     order by f.played_at_utc desc limit 1;

    if seen is not null and jsonb_typeof(seen) = 'object'
       and (scrobble is null or (seen->>'seen_at')::timestamptz > (scrobble->>'playedAt')::timestamptz) then
        return jsonb_build_object('nowPlaying', false, 'track', seen->>'track', 'artist', seen->>'artist',
                                  'album', seen->>'album', 'image', seen->>'image', 'playedAt', seen->>'seen_at');
    end if;
    return scrobble;
end $$;

revoke execute on function public.api_now_playing() from public;
do $$
begin
    if exists (select 1 from pg_roles where rolname = 'authenticated') then
        execute 'grant execute on function public.api_now_playing() to authenticated';
        execute 'revoke execute on function public.api_now_playing() from anon';
    end if;
end $$;
