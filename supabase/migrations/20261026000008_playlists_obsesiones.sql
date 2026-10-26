-- =====================================================================
-- Sona · Migración 0028 · Fase 6 · Playlists: Obsesiones mensuales
-- =====================================================================
-- Decisiones (26/10/2026):
-- * Cada mes, sus 30 canciones más escuchadas, en el orden de Tops: escuchas,
--   minutos y escucha más reciente (y, por último, la clave de la pista para que
--   el orden sea siempre el mismo).
-- * El mes en curso es solo vista previa. Un mes cerrado se CONGELA 72 horas
--   después de terminar (medianoche de Madrid + 72 h), para dar margen a
--   scrobbles tardíos. Se guarda la identidad y la posición de cada canción
--   (y sus cifras); el ID de Spotify NO se congela: se consulta en dim_track al
--   crear la playlist, por si llega más tarde.
-- * Nada se crea solo: la playlist privada la crea una acción de la propietaria
--   desde la web (api_playlist_request → pg_net → servicio de ingesta, con el
--   secreto del Vault; la web no tiene claves de Spotify).
-- * Si Spotify crea la playlist pero falla al añadir canciones, el siguiente
--   intento completa ESA playlist (se guarda su ID nada más crearla).
-- Tablas nuevas y dos columnas nuevas en spotify_token: no toca datos.
-- =====================================================================

-- Cuándo se autorizó Spotify y con qué permisos (el refresh token caduca a los
-- 6 meses de autorizar; refrescarlo no lo alarga)
alter table spotify_token add column authorized_at timestamptz;
alter table spotify_token add column scopes text;

-- ---------------------------------------------------------------------
-- Selección congelada
-- ---------------------------------------------------------------------
create table monthly_obsession_month (
    month       date        primary key check (month = date_trunc('month', month)),
    frozen_at   timestamptz not null default now(),
    tracks      smallint    not null,           -- ≤ 30 (un mes con pocas canciones)
    cut_plays   int,                            -- escuchas del puesto 30
    tied_total  int,                            -- canciones del mes con esas escuchas
    tied_in     int                             -- de ellas, cuántas entraron
);

create table monthly_obsession (
    month        date      not null references monthly_obsession_month (month),
    rank         smallint  not null check (rank between 1 and 30),
    track_key    bigint    not null references dim_track (track_key),
    plays        int       not null,
    minutes      numeric   not null,
    last_played  timestamptz not null,
    primary key (month, rank),
    unique (month, track_key)
);

-- ---------------------------------------------------------------------
-- Playlists creadas en Spotify (una por tipo y periodo)
-- ---------------------------------------------------------------------
create table spotify_playlist_created (
    kind             text        not null check (kind in ('obsesiones_mensuales')),
    period           date        not null,
    name             text        not null,
    description      text        not null,
    playlist_id      text,                       -- se guarda nada más crearla en Spotify
    url              text,
    status           text        not null check (status in ('creating', 'created', 'complete', 'failed')),
    tracks_expected  smallint    not null,
    tracks_added     smallint    not null default 0,
    excluded         jsonb       not null default '[]',   -- canciones que se dejaron fuera a sabiendas
    snapshot_id      text,
    last_error       text,
    created_at       timestamptz not null default now(),
    updated_at       timestamptz not null default now(),
    primary key (kind, period)
);

-- Peticiones de la web (comprobar en Spotify o crear), que atiende el servicio de ingesta
create table playlist_job (
    id                bigint      generated always as identity primary key,
    kind              text        not null check (kind in ('obsesiones_mensuales')),
    period            date        not null,
    action            text        not null check (action in ('check', 'create')),
    allow_incomplete  boolean     not null default false,  -- crear sin las canciones que falten o rechace Spotify
    status            text        not null default 'queued' check (status in ('queued', 'running', 'done', 'failed')),
    result            jsonb,
    error             text,
    created_at        timestamptz not null default now(),
    started_at        timestamptz,
    finished_at       timestamptz
);
create index playlist_job_period_idx on playlist_job (kind, period, created_at desc);

alter table monthly_obsession_month  enable row level security;
alter table monthly_obsession        enable row level security;
alter table spotify_playlist_created enable row level security;
alter table playlist_job             enable row level security;

-- ---------------------------------------------------------------------
-- Selección de un mes, calculada ahora (mes en curso o aún sin congelar)
-- ---------------------------------------------------------------------
create function analytics.monthly_selection(p_month date)
returns table (rank int, track_key bigint, plays int, minutes numeric, last_played timestamptz)
language sql stable as $$
    select (row_number() over (order by sum(plays) desc, coalesce(sum(minutes), 0) desc, max(last_played) desc,
                                     track_key))::int,
           track_key, sum(plays)::int, round(coalesce(sum(minutes), 0), 2), max(last_played)
      from analytics.mv_daily_track
     where local_date >= p_month and local_date < (p_month + interval '1 month')::date
     group by track_key
     order by 1
     limit 30
$$;

-- Empate en el corte: cuántas canciones del mes tienen las escuchas del puesto 30
create function analytics.monthly_tie(p_month date)
returns table (cut_plays int, tied_total int, tied_in int)
language sql stable as $$
    with sel as (select * from analytics.monthly_selection(p_month)),
    cut as (select plays from sel where rank = 30),
    month_tracks as (
        select track_key, sum(plays)::int as plays from analytics.mv_daily_track
         where local_date >= p_month and local_date < (p_month + interval '1 month')::date
         group by track_key
    )
    select cut.plays,
           (select count(*)::int from month_tracks m where m.plays = cut.plays),
           (select count(*)::int from sel where sel.plays = cut.plays)
      from cut
$$;

-- Cuándo se congela un mes: medianoche de Madrid del día 1 del mes siguiente + 72 h
create function analytics.monthly_freeze_at(p_month date)
returns timestamptz
language sql immutable as $$
    select ((p_month + interval '1 month')::date::timestamp at time zone 'Europe/Madrid') + interval '72 hours'
$$;

-- Congela todos los meses que ya pueden congelarse y aún no lo están (lo llama
-- la sincronización tras refrescar la analítica; la primera vez, todo el histórico)
create function analytics.freeze_monthly_obsessions(p_now timestamptz default now())
returns int
language plpgsql as $$
declare
    m date;
    n int := 0;
    t record;
begin
    for m in
        select gs::date
          from generate_series((select date_trunc('month', min(local_date)) from analytics.mv_daily_track),
                               date_trunc('month', (p_now at time zone 'Europe/Madrid')), interval '1 month') gs
         where analytics.monthly_freeze_at(gs::date) <= p_now
           and not exists (select 1 from public.monthly_obsession_month x where x.month = gs::date)
         order by 1
    loop
        select * into t from analytics.monthly_tie(m);
        insert into public.monthly_obsession_month (month, tracks, cut_plays, tied_total, tied_in)
        select m, count(*), t.cut_plays, t.tied_total, t.tied_in from analytics.monthly_selection(m)
        having count(*) > 0;
        if found then
            insert into public.monthly_obsession (month, rank, track_key, plays, minutes, last_played)
            select m, rank, track_key, plays, minutes, last_played from analytics.monthly_selection(m);
            n := n + 1;
        end if;
    end loop;
    return n;
end $$;

-- ---------------------------------------------------------------------
-- API de la web (solo la propietaria)
-- ---------------------------------------------------------------------

-- Meses disponibles, con su estado (para el selector)
create function public.api_playlist_months(p_today date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (
        select coalesce(jsonb_agg(jsonb_build_object(
                   'month', gs::date,
                   'frozen', f.month is not null,
                   'playlist_status', p.status,
                   'playlist_url', p.url
               ) order by gs), '[]')
          from generate_series((select date_trunc('month', min(local_date)) from analytics.mv_daily_track),
                               date_trunc('month', p_today), interval '1 month') gs
          left join public.monthly_obsession_month f on f.month = gs::date
          left join public.spotify_playlist_created p on p.kind = 'obsesiones_mensuales' and p.period = gs::date
    );
end $$;

-- Vista previa de un mes: estado, empate, las 30 canciones (con su ID de
-- Spotify de ahora), la playlist si existe, la última comprobación y si hay
-- una petición en marcha
create function public.api_monthly_obsession(p_month date, p_today date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare
    m        date := date_trunc('month', p_month)::date;
    frozen   public.monthly_obsession_month;
    state    text;
    tracks   jsonb;
    tie      jsonb;
begin
    perform public._sona_require_owner();
    select * into frozen from public.monthly_obsession_month where month = m;
    state := case when frozen.month is not null then 'congelado'
                  when m = date_trunc('month', p_today)::date then 'en_curso'
                  else 'pendiente' end;

    with sel as (
        select o.rank, o.track_key, o.plays, o.minutes, o.last_played
          from public.monthly_obsession o where frozen.month is not null and o.month = m
        union all
        select s.rank, s.track_key, s.plays, s.minutes, s.last_played
          from analytics.monthly_selection(m) s where frozen.month is null
    )
    select coalesce(jsonb_agg(jsonb_build_object(
               'rank', sel.rank, 'track_key', sel.track_key, 'plays', sel.plays, 'minutes', sel.minutes,
               'last_played', sel.last_played, 'name', ti.name, 'artist_name', ti.artist_name,
               'album_name', ti.album_name, 'cover', coalesce(ti.cover_md, ti.cover_url, ti.cover_sm),
               'spotify_track_id', d.spotify_track_id
           ) order by sel.rank), '[]')
      into tracks
      from sel
      join analytics.mv_track_info ti using (track_key)
      join public.dim_track d using (track_key);

    if frozen.month is not null then
        tie := jsonb_build_object('cut_plays', frozen.cut_plays, 'tied_total', frozen.tied_total, 'tied_in', frozen.tied_in);
    else
        select to_jsonb(t) into tie from analytics.monthly_tie(m) t;
    end if;

    return jsonb_build_object(
        'month', m,
        'state', state,
        'frozen_at', frozen.frozen_at,
        'freeze_at', analytics.monthly_freeze_at(m),
        'tie', tie,
        'tracks', tracks,
        'playlist', (select to_jsonb(p) from public.spotify_playlist_created p
                      where p.kind = 'obsesiones_mensuales' and p.period = m),
        'last_check', (select jsonb_build_object('id', j.id, 'finished_at', j.finished_at, 'result', j.result)
                         from public.playlist_job j
                        where j.kind = 'obsesiones_mensuales' and j.period = m and j.action = 'check' and j.status = 'done'
                        order by j.created_at desc limit 1),
        'active_job', (select jsonb_build_object('id', j.id, 'action', j.action, 'status', j.status)
                         from public.playlist_job j
                        where j.kind = 'obsesiones_mensuales' and j.period = m
                          and j.status in ('queued', 'running') and j.created_at > now() - interval '3 minutes'
                        order by j.created_at desc limit 1)
    );
end $$;

-- Pide al servicio de ingesta que compruebe las canciones en Spotify o que cree
-- la playlist. Solo meses congelados; una petición en marcha por mes.
create function public.api_playlist_request(p_month date, p_action text, p_allow_incomplete boolean default false)
returns jsonb
language plpgsql volatile security definer set search_path = '' as $$
declare
    m      date := date_trunc('month', p_month)::date;
    job_id bigint;
    url    text;
    token  text;
begin
    perform public._sona_require_owner();
    if p_action not in ('check', 'create') then
        raise exception 'Acción no válida' using errcode = '22023';
    end if;
    if not exists (select 1 from public.monthly_obsession_month where month = m) then
        raise exception 'Ese mes aún no está cerrado y congelado' using errcode = '22023';
    end if;
    -- Doble clic o dos pestañas: se devuelve la petición que ya está en marcha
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

    -- pg_net envía la petición al confirmar la transacción (asíncrona)
    perform net.http_post(
        url := replace(url, '/api/sync', '/api/playlist'),
        headers := jsonb_build_object('Content-Type', 'application/json', 'Authorization', 'Bearer ' || token),
        body := jsonb_build_object('job_id', job_id),
        timeout_milliseconds := 120000
    );
    return jsonb_build_object('job_id', job_id, 'reused', false);
end $$;

-- Estado de una petición (la web lo consulta cada segundo mientras dura)
create function public.api_playlist_job(p_id bigint) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (select jsonb_build_object('id', id, 'action', action, 'status', status, 'result', result,
                                      'error', error, 'created_at', created_at, 'finished_at', finished_at)
              from public.playlist_job where id = p_id);
end $$;

-- Estado de la autorización de Spotify (para avisar antes de que caduque)
create function public.api_spotify_auth_status() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
    perform public._sona_require_owner();
    return (
        select jsonb_build_object(
            'authorized_at', t.authorized_at,
            'expires_at', t.authorized_at + interval '6 months',
            'can_create_playlists', coalesce(t.scopes like '%playlist-modify-private%', false),
            'auth_error', (select value from public.ingest_state where key = 'spotify_auth_error')
        )
          from (select 1) one
          left join public.spotify_token t on t.id = 1
    );
end $$;

revoke all on all tables in schema analytics from public;
revoke execute on all functions in schema analytics from public;
revoke execute on function public.api_playlist_months(date), public.api_monthly_obsession(date, date),
       public.api_playlist_request(date, text, boolean), public.api_playlist_job(bigint),
       public.api_spotify_auth_status() from public;
do $$
begin
    if exists (select 1 from pg_roles where rolname = 'authenticated') then
        execute 'grant execute on function public.api_playlist_months(date), public.api_monthly_obsession(date, date),
                 public.api_playlist_request(date, text, boolean), public.api_playlist_job(bigint),
                 public.api_spotify_auth_status() to authenticated';
        execute 'revoke execute on function public.api_playlist_months(date), public.api_monthly_obsession(date, date),
                 public.api_playlist_request(date, text, boolean), public.api_playlist_job(bigint),
                 public.api_spotify_auth_status() from anon';
    end if;
end $$;
