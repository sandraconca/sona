-- =====================================================================
-- Sona · Migración 0011 · Capa de acceso para la web (Fase 4)
-- =====================================================================
-- La web (Server Components de Next.js) llama a estas funciones con la
-- sesión de Supabase Auth del usuario. Cada una:
--   * es SECURITY DEFINER (se ejecuta con permisos del propietario, que sí
--     puede leer el esquema analytics) con search_path vacío (nombres
--     siempre cualificados: evita suplantaciones de objetos);
--   * comprueba primero que el usuario autenticado es la propietaria
--     (email guardado en app_config, no en el repo); si no, error 42501;
--   * devuelve JSON (la web no necesita conocer tipos de columnas).
-- Solo el rol `authenticated` puede ejecutarlas; `anon` y `public`, no.
-- =====================================================================

create table public.app_config (
    key    text primary key,
    value  text not null
);
alter table public.app_config enable row level security;
comment on table public.app_config is 'Configuración de la app. owner_email = único usuario con acceso a los datos.';

create function public._sona_require_owner() returns void
language plpgsql stable security definer set search_path = '' as $$
begin
    if auth.uid() is null or not exists (
        select 1
          from auth.users u
          join public.app_config c on c.key = 'owner_email'
         where u.id = auth.uid() and lower(u.email) = lower(c.value)
    ) then
        raise exception 'No autorizado' using errcode = '42501';
    end if;
end $$;

-- Plantilla: comprobar dueña → devolver el resultado de analytics.* como JSON.
create function public.api_period_bounds(p_period text, p_anchor date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select to_jsonb(x) from analytics.period_bounds(p_period, p_anchor) x);
end $$;

create function public.api_kpis(p_period text, p_anchor date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select coalesce(jsonb_agg(to_jsonb(x)), '[]'::jsonb) from analytics.kpis(p_period, p_anchor) x);
end $$;

create function public.api_series(p_period text, p_anchor date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select coalesce(jsonb_agg(to_jsonb(x) order by x.bucket), '[]'::jsonb) from analytics.series(p_period, p_anchor) x);
end $$;

create function public.api_top(p_entity text, p_period text, p_anchor date, p_limit int default 10, p_offset int default 0)
returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    if p_limit > 50 then p_limit := 50; end if;
    return (select coalesce(jsonb_agg(to_jsonb(x) order by x.rank), '[]'::jsonb)
              from analytics.top(p_entity, p_period, p_anchor, p_limit, p_offset) x);
end $$;

create function public.api_top_insights(p_entity text, p_period text, p_anchor date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select to_jsonb(x) from analytics.top_insights(p_entity, p_period, p_anchor) x);
end $$;

create function public.api_clock(p_from date, p_to date, p_filter text default 'todos') returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select coalesce(jsonb_agg(to_jsonb(x) order by x.dow, x.hour), '[]'::jsonb)
              from analytics.clock(p_from, p_to, p_filter) x);
end $$;

create function public.api_franjas(p_from date, p_to date, p_filter text default 'todos') returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select coalesce(jsonb_agg(to_jsonb(x) order by x.orden), '[]'::jsonb)
              from analytics.franjas(p_from, p_to, p_filter) x);
end $$;

create function public.api_obsession(p_anchor date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select to_jsonb(x) from analytics.obsession(p_anchor, 1) x);
end $$;

create function public.api_streaks() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select to_jsonb(x) from analytics.streaks() x);
end $$;

create function public.api_calendar(p_from date, p_to date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select coalesce(jsonb_agg(to_jsonb(x) order by x.date), '[]'::jsonb) from analytics.calendar(p_from, p_to) x);
end $$;

-- "Actualizado hace X": último refresco de la analítica y último scrobble.
create function public.api_updated_at() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return jsonb_build_object(
        'analytics_refreshed_at', (select value->>'at' from public.ingest_state where key = 'analytics_refreshed_at'),
        'last_scrobble_at',       (select max(played_at_utc) from public.fact_scrobble),
        'today',                  ((now() at time zone 'Europe/Madrid')::date)
    );
end $$;

-- Permisos: nadie salvo `authenticated` (y la comprobación de dueña dentro).
revoke execute on function public._sona_require_owner() from public;
revoke execute on function public.api_period_bounds(text, date), public.api_kpis(text, date),
       public.api_series(text, date), public.api_top(text, text, date, int, int),
       public.api_top_insights(text, text, date), public.api_clock(date, date, text),
       public.api_franjas(date, date, text), public.api_obsession(date), public.api_streaks(),
       public.api_calendar(date, date), public.api_updated_at()
    from public;
do $$
begin
    if exists (select 1 from pg_roles where rolname = 'authenticated') then
        execute 'revoke execute on function public._sona_require_owner() from anon, authenticated';
        execute 'grant execute on function public.api_period_bounds(text, date), public.api_kpis(text, date),
                 public.api_series(text, date), public.api_top(text, text, date, int, int),
                 public.api_top_insights(text, text, date), public.api_clock(date, date, text),
                 public.api_franjas(date, date, text), public.api_obsession(date), public.api_streaks(),
                 public.api_calendar(date, date), public.api_updated_at() to authenticated';
        execute 'revoke execute on function public.api_period_bounds(text, date), public.api_kpis(text, date),
                 public.api_series(text, date), public.api_top(text, text, date, int, int),
                 public.api_top_insights(text, text, date), public.api_clock(date, date, text),
                 public.api_franjas(date, date, text), public.api_obsession(date), public.api_streaks(),
                 public.api_calendar(date, date), public.api_updated_at() from anon';
        -- El rol que ejecuta las funciones definer (postgres) necesita usar analytics:
        -- ya lo tiene como propietario. La API no ve el esquema analytics.
    end if;
end $$;
