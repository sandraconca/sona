-- =====================================================================
-- Sona · Migración · Playlists que la propietaria ha hecho públicas
-- =====================================================================
-- Decisión del 31/10/2026: Sona debe poder actualizar una playlist suya
-- aunque la propietaria la haya hecho pública en Spotify. Para eso Spotify
-- exige además el permiso playlist-modify-public (con solo -private responde
-- 403). El estado de la autorización indica si ese permiso ya está concedido
-- para que la web avise de que hay que volver a autorizar.
-- Solo cambia la función: no toca datos.
-- =====================================================================

create or replace function public.api_spotify_auth_status() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (
        select jsonb_build_object(
            'authorized_at', t.authorized_at,
            'expires_at', t.authorized_at + interval '6 months',
            'can_create_playlists', coalesce(t.scopes like '%playlist-modify-private%', false),
            -- actualizar una playlist que se ha hecho pública en Spotify
            'can_modify_public', coalesce(t.scopes like '%playlist-modify-public%', false),
            'auth_error', (select value from public.ingest_state where key = 'spotify_auth_error')
        )
          from (select 1) one
          left join public.spotify_token t on t.id = 1
    );
end $$;
