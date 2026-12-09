-- Escuchas desde ListenBrainz (09/12/2026), con Spotify de reserva.
-- Cada sincronización guarda en ingest_state.listen_source_health si
-- ListenBrainz se ha quedado atrás: Spotify ha registrado al menos 3 escuchas
-- posteriores a su última escucha y la primera acabó hace más de 3 h.
-- La web lo muestra junto al aviso de «sin sincronizar».
-- `create or replace` conserva los permisos de la función.
create or replace function public.api_updated_at() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return jsonb_build_object(
        'analytics_refreshed_at', (select value->>'at' from public.ingest_state where key = 'analytics_refreshed_at'),
        'sync_checked_at',        (select value->>'at' from public.ingest_state where key = 'sync_succeeded_at'),
        'last_scrobble_at',       (select max(played_at_utc) from public.fact_scrobble),
        'today',                  ((now() at time zone 'Europe/Madrid')::date),
        -- null si no hay aviso (o si la fuente ya no es ListenBrainz)
        'source_alert',           (select jsonb_build_object('last_listen_at', h.value->>'last_listen_at',
                                                             'spotify_plays', (h.value->>'spotify_after')::int)
                                     from public.ingest_state h
                                     join public.ingest_state s on s.key = 'listen_source'
                                    where h.key = 'listen_source_health'
                                      and (h.value->>'alert')::boolean
                                      and s.value->>'source' = 'listenbrainz')
    );
end $$;
