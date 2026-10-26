-- La comprobación de Last.fm puede tener éxito sin nuevas escuchas. No es
-- necesario recalcular las vistas para distinguir silencio de datos atrasados.
create or replace function public.api_updated_at() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return jsonb_build_object(
        'analytics_refreshed_at', (select value->>'at' from public.ingest_state where key = 'analytics_refreshed_at'),
        'sync_checked_at',        (select value->>'at' from public.ingest_state where key = 'sync_succeeded_at'),
        'last_scrobble_at',       (select max(played_at_utc) from public.fact_scrobble),
        'today',                  ((now() at time zone 'Europe/Madrid')::date)
    );
end $$;
revoke execute on function public.api_updated_at() from public;
