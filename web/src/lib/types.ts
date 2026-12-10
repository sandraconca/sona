// Tipos de lo que devuelven las funciones public.api_* (JSON).
// Los nombres de campo son los de las columnas de analytics.* en la base.

import type { GenreGroup } from "@/lib/genres";

export type PeriodKey = "day" | "week" | "month" | "year";
export type TopEntity = "artist" | "album" | "track";

export type KpiRow = {
  periodo: "actual" | "anterior";
  desde: string;
  hasta: string;
  plays: number;
  minutes: number;
  minutes_est_pct: number;
  artists: number;
  albums: number;
  tracks: number;
  discoveries: number;
};

export type SeriesBucket = {
  bucket: number;
  cur_start: string;
  cur_plays: number | null; // null = casilla futura del periodo en curso
  prev_start: string;
  prev_plays: number;
};

export type Movement = "up" | "down" | "same" | "new";

export type TopItem = {
  rank: number;
  key: string;
  name: string;
  subtitle: string | null; // artista (álbumes y canciones)
  album_name: string | null; // álbum en el que más ha sonado (solo canciones)
  image_url: string | null; // grande (≈ 640 px)
  image_md: string | null; // ≈ 300 px
  image_sm: string | null; // ≈ 64–160 px
  macro: string | null;
  plays: number;
  minutes: number;
  last_played: string;
  first_played: string | null;
  prev_rank: number | null;
  movement: Movement;
  movement_n: number | null;
  daily: { fecha?: string; hora?: string; escuchas: number }[];
};

export type TopInsights = {
  leader_key: string | null;
  leader_name: string | null;
  leader_streak: number;
  new_in_top10: number;
  top10_share: number;
};

export type Obsession = {
  rank: number;
  track_key: number;
  name: string;
  artist_name: string;
  album_name: string | null; // álbum en el que más ha sonado la canción
  cover_url: string | null;
  cover_md: string | null;
  plays_7d: number;
  weekly_avg: number;
  excess: number;
  ratio: number;
  daily: { fecha: string; escuchas: number }[];
  max_streak: number;
  max_streak_date: string;
};

// Canción del mes / del año (Resumen con Mes o Año): la nº 1 de Tops → Canciones
export type PeriodSong = {
  period: "month" | "year";
  is_current: boolean; // periodo en curso: cifras hasta hoy
  track_key: number;
  name: string;
  artist_name: string;
  album_name: string | null;
  cover_url: string | null;
  cover_md: string | null;
  plays: number;
  minutes: number;
  total_plays: number; // todas tus escuchas del periodo
  share: number | null; // % de tus escuchas del periodo
  days: number; // días distintos en que sonó
  days_total: number; // días del periodo (hasta hoy si está en curso)
  // Por mes (Año) o por semana de lunes a domingo, recortada al mes (Mes)
  buckets: { desde: string; hasta: string; escuchas: number }[];
};

export type Streaks = {
  current_len: number;
  current_from: string | null;
  current_to: string | null;
  played_today: boolean;
  best_len: number;
  best_from: string | null;
  best_to: string | null;
};

export type CalendarDay = { date: string; dow: number; plays: number; minutes: number };

export type ClockCell = { dow: number; hour: number; plays: number; days: number; avg_plays: number };

export type Franja = {
  orden: number;
  franja: string;
  desde: number;
  hasta: number;
  plays: number;
  pct: number;
  artist_key: number | null;
  artist_name: string | null;
  artist_image: string | null;
  artist_image_sm: string | null;
  macro: string | null;
};

export type UpdatedAt = {
  analytics_refreshed_at: string | null;
  sync_checked_at?: string | null;
  last_scrobble_at: string | null;
  today: string;
  // ListenBrainz se ha quedado atrás (Spotify ve escuchas que no llegan). Null si todo va bien.
  source_alert?: { last_listen_at: string | null; spotify_plays: number } | null;
};

// ---------------------------------------------------------------------
// Fase 5 · Obsesión
// ---------------------------------------------------------------------

export type ObsessionEntity = "track" | "artist" | "album";

export type ObsessionDetail = {
  entity: ObsessionEntity;
  key: string;
  name: string;
  artist_name: string | null;   // canción y álbum
  album_name: string | null;    // canción
  macro: string | null;         // artista
  image: string | null;
  image_md: string | null;
  image_sm: string | null;
  plays_7d: number;
  weekly_avg: number;
  ratio: number;
  share_pct: number;            // % de todas tus escuchas de esos 7 días
  first_day: string;
  day_n: number;                // días desde la primera escucha (1 = ese mismo día)
  trend: "up" | "same" | "down";
  franja: string | null;        // franja del día en la que más suena (30 días)
  franja_pct: number | null;
  extra: {
    max_streak?: number; max_streak_date?: string;        // canción
    days_in_a_row?: number; tracks_7d?: number;           // artista
    tracks_heard?: number; total_tracks?: number | null;  // álbum
  };
  daily: { fecha: string; escuchas: number }[];           // 30 días
  typical: { n: number; peak_day: number; curve: number[]; scale: number } | null;
};

export type RadarItem = {
  track_key: number;
  name: string;
  artist_name: string;
  album_name: string | null;
  cover_sm: string | null;
  plays_7d: number;
  weekly_avg: number;
  ratio: number;
  daily: number[];   // 7 días
};

export type ObsessionHistoryItem = {
  period_start: string;
  key: string;
  name: string;
  artist_name: string | null;
  album_name: string | null;
  image: string | null;
  image_md: string | null;
  plays_7d: number;
  status: "vivo" | "olvido" | "vuelta";
};

export type LoopRecord = {
  record: "seguidas" | "dia" | "semanas" | "artista";
  key: string;
  value: number;
  d_from: string | null;
  d_to: string | null;
  name: string;
  artist_name: string | null;
  album_name: string | null;
  image_sm: string | null;
};

// ---------------------------------------------------------------------
// Fase 5 · Descubrir
// ---------------------------------------------------------------------

export type DiscoveryKpis = {
  new_cur: number;
  new_prev: number;
  share_new_cur: number | null;
  share_new_prev: number | null;
  cohort_month: string;
  cohort_n: number;            // descubiertos ese mes y escuchados en ≥ 2 días
  cohort_all: number;          // todos los descubiertos ese mes
  cohort_stayed_pct: number | null;   // de los primeros, % con escucha en 60 días
  mainstream_cur: number | null;
  mainstream_prev_year: number | null;
  prev_year: number;
};

export type Discovery = {
  artist_key: number;
  name: string;
  image: string | null;
  image_sm: string | null;
  has_photo: boolean;
  first_day: string;
  first_song: string;
  plays: number;
  days: number;
  arrival: string | null;   // «Llegó por» (solo desde el 24/10/2026)
  total: number;            // descubrimientos del periodo
  hooked: number;           // de ellos, con enganche (≥ 3 días)
};

export type DiscoveryCohort = {
  year: number;
  n: number;
  again: number;
  next_year: number;
  top50: number;
  crushes: { artist_key: number; name: string; image_sm: string | null; first_day: string; rank: number }[];
};

export type MissedArtist = {
  artist_key: number; name: string; image: string | null; image_sm: string | null;
  spotify_artist_id: string | null; total: number; last_day: string; best_rank: number | null; best_year: number | null;
};

export type ReturnedArtist = {
  artist_key: number; name: string; image: string | null; image_sm: string | null;
  gap_days: number; back_day: string; plays: number;
};

export type HiddenGem = {
  artist_key: number; name: string; image: string | null; image_sm: string | null;
  listeners: number; share_pct: number | null; my_plays: number; global_plays: number | null;
};

// ---------------------------------------------------------------------
// Fase 5 · Viaje en el tiempo
// ---------------------------------------------------------------------

export type HistoryTotals = {
  first_played: string;        // marca de tiempo UTC de tu primera escucha
  plays: number;
  artists: number;
  best_streak: number;         // días seguidos con música (récord)
  best_from: string | null;
  best_to: string | null;
};

export type OnThisDayScope = "dia" | "semana" | "mes";

export type OnThisDayItem = {
  year: number;
  date: string;                // la misma fecha de ese año
  from: string;
  to: string;
  track_key: number | null;    // nulo: ese día (semana, mes) no sonó nada
  name: string | null;
  artist_name: string | null;
  album_name: string | null;
  cover_url: string | null;
  plays: number | null;
};

export type YearSummary = {
  year: number;
  plays: number;
  artists: number;
  discoveries: number | null;  // nulo en 2017 (no cuentan)
  first_day: string;
  last_day: string;
  top_artist: { artist_key: number; name: string; plays: number; image: string | null; has_photo: boolean };
  top_track: { track_key: number; name: string; artist_name: string; album_name: string | null; cover: string | null; plays: number };
  top_album: { album_group: string; name: string; artist_name: string; cover: string | null; plays: number } | null;
  mix: Partial<Record<GenreGroup, number>>;   // escuchas por grupo de géneros
  best_day: { date: string; plays: number };
  song_day: { date: string; plays: number; name: string; artist_name: string };
  top20: number;
  top20_alive: number;         // de sus 20 artistas top, cuántos suenan este año
};

export type Era = {
  name: string;
  group: Exclude<GenreGroup, "resto">;
  group_pct: number;
  from: string;
  to: string | null;           // nulo: sigue hasta hoy
  semesters: number;
  plays: number;
  artists: { artist_key: number; name: string; image: string | null; has_photo: boolean; share: number }[];
  albums: { album_group: string; name: string; artist_name: string; cover: string | null }[];   // hasta 4: la «portada»
  tracks: { track_key: number; name: string; artist_name: string; plays: number }[];           // sus 3 canciones
};

export type ReleaseYears = {
  year: number;
  plays: number;
  known: number | null;        // escuchas con fecha de lanzamiento
  median: number | null;
  nostalgia_pct: number | null;
  fresh_pct: number | null;
  bins: { y: number; plays: number }[];
  oldest: { name: string; artist_name: string; release_year: number } | null;
};

export type Milestones = {
  total: number;
  reached: { mark: number; at: string; name: string; artist_name: string }[];
  next: { mark: number; per_day: number; eta: string | null };
};

// ---------------------------------------------------------------------
// Fase 5 · Géneros
// ---------------------------------------------------------------------

export type GenrePeriod = PeriodKey | "all";   // "all" = siempre (sin comparación)

export type GenreGroupDetail = {
  group: GenreGroup;
  ever: number;                                   // escuchas desde 2017
  peak: { quarter: string; pct: number } | null;  // su mejor trimestre (≥ 300 escuchas)
  artists: { artist_key: number; name: string; image: string | null; has_photo: boolean; plays: number }[];
  riser: { name: string; delta: number } | null;  // el artista que más sube frente al periodo anterior
  micro: string[];                                // sus microgéneros del periodo
};

export type GenreOverview = {
  from: string;
  to: string;
  prev_from: string | null;
  prev_to: string | null;
  mix_cur: Record<string, number>;               // escuchas por macrogénero (incluye "Sin género")
  mix_prev: Record<string, number>;
  variety_cur: number | null;
  variety_prev: number | null;
  variety_beats: number | null;                   // % de tus semanas / meses / años menos variados
  variety_grain: "week" | "month" | "year";
  micro_cur: number;
  micro_prev: number;
  ever_total: number;
  groups: GenreGroupDetail[];
};

export type Microgenre = { name: string; plays: number; rank: number; prev_rank: number | null };

export type GenreFranjaRow = { franja: 1 | 2 | 3 | 4; macro: string; plays: number };

export type RiverRow = { quarter: string; grp: GenreGroup; plays: number };

// ---------------------------------------------------------------------
// Fase 6 · Playlists
// ---------------------------------------------------------------------

export type PlaylistStatus = "creating" | "created" | "complete" | "failed";

export type PlaylistMonth = {
  month: string;                     // "AAAA-MM-01"
  frozen: boolean;
  playlist_status: PlaylistStatus | null;
  playlist_url: string | null;
};

export type SongProblem = {
  rank: number;
  track_key: number;
  name: string;
  artist: string;
  reason: "sin_id" | "no_existe" | "no_disponible";
};

/** Tipos de playlist que Sona sabe guardar (columna `kind` en la base). */
export type PlaylistKind = "obsesiones_mensuales" | "eras";

export type PlaylistTrack = {
  rank: number;
  track_key: number;
  plays: number;
  minutes: number;
  last_played: string;
  name: string;
  artist_name: string;
  album_name: string | null;
  cover: string | null;
  spotify_track_id: string | null;   // el de ahora (no se congela)
};

/** Lo común a cualquier playlist: su selección, lo guardado en Spotify y las peticiones. */
export type PlaylistSelection = {
  tracks: PlaylistTrack[];
  playlist: {
    status: PlaylistStatus;
    name: string;
    playlist_id: string | null;
    url: string | null;
    tracks_expected: number;
    tracks_added: number;
    excluded: SongProblem[];
    last_error: string | null;
    created_at: string;
    updated_at: string;
  } | null;
  last_check: { id: number; finished_at: string; result: { checked: number; problems: SongProblem[] } } | null;
  active_job: { id: number; action: "check" | "create"; status: "queued" | "running" } | null;
};

export type MonthlyObsession = PlaylistSelection & {
  month: string;
  state: "congelado" | "en_curso" | "pendiente";
  frozen_at: string | null;
  freeze_at: string;                 // cuándo se congela (UTC)
  tie: { cut_plays: number | null; tied_total: number | null; tied_in: number | null } | null;
};

/** Playlist de una era de Viaje en el tiempo: sus 50 más escuchadas (nunca se congela). */
export type EraPlaylist = PlaylistSelection & {
  era_from: string;                  // "AAAA-MM-DD": identifica la era y su playlist
  era_to: string | null;             // null: la era actual, aún abierta
  era_name: string;                  // «Indie con Lorde» (el de Viaje en el tiempo)
  is_open: boolean;
  name: string;                      // nombre de la playlist: «2017-2019»
};

export type PlaylistJob = {
  id: number;
  action: "check" | "create";
  status: "queued" | "running" | "done" | "failed";
  result:
    | { checked: number; problems: SongProblem[] }
    | { status: "complete"; url: string; tracks?: number; excluded?: SongProblem[]; updated?: boolean }
    | { status: "blocked"; problems: SongProblem[] }
    | null;
  error: string | null;
  created_at: string;
  finished_at: string | null;
};

export type SpotifyAuthStatus = {
  authorized_at: string | null;
  expires_at: string | null;
  can_create_playlists: boolean;
  can_modify_public: boolean;    // permiso para actualizar playlists que se han hecho públicas en Spotify
  auth_error: { at: string } | null;
};
