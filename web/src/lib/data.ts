// Capa de datos: TODAS las lecturas de la web pasan por aquí.
//
// * Solo en el servidor ("server-only"): el navegador nunca ve consultas ni claves.
// * Cada función llama a una función public.api_* de Supabase con la sesión del
//   usuario; la base de datos comprueba en cada llamada que es la propietaria.
// * Caché "use cache: private": el resultado se reutiliza dentro de la misma
//   petición y el navegador lo guarda 5 minutos para que navegar sea inmediato.
//   No se guarda en el servidor (en Vercel la memoria no sobrevive entre
//   peticiones y una caché compartida sería de pago).
import "server-only";

import { DEMO, DEMO_TODAY } from "@/lib/demo-config";
import { demoRpc } from "@/lib/demo";

import { cacheLife } from "next/cache";

import { madridToday } from "@/lib/period";
import { createClient } from "@/lib/supabase/server";
import type {
  CalendarDay,
  Franja,
  KpiRow,
  Obsession,
  PeriodSong,
  PeriodKey,
  SeriesBucket,
  Streaks,
  TopEntity,
  TopInsights,
  TopItem,
  UpdatedAt,
  ClockCell,
  Discovery,
  DiscoveryCohort,
  DiscoveryKpis,
  HiddenGem,
  LoopRecord,
  MissedArtist,
  ReturnedArtist,
  ObsessionDetail,
  ObsessionEntity,
  ObsessionHistoryItem,
  RadarItem,
  Era,
  HistoryTotals,
  Milestones,
  OnThisDayItem,
  OnThisDayScope,
  ReleaseYears,
  YearSummary,
  GenreFranjaRow,
  GenreOverview,
  GenrePeriod,
  Microgenre,
  RiverRow,
  MonthlyObsession,
  EraPlaylist,
  PlaylistMonth,
  SpotifyAuthStatus,
} from "@/lib/types";

// 5 minutos en el navegador; nunca más de 1 hora sin volver a pedirlo.
const LIFE = { stale: 300, revalidate: 300, expire: 3600 };

async function rpc<T>(fn: string, args: Record<string, unknown> = {}): Promise<T> {
  // Demo pública: la foto de los datos en lugar de Supabase (ver lib/demo.ts)
  if (DEMO) return demoRpc<T>(fn, args);
  const supabase = await createClient();
  const { data, error } = await supabase.rpc(fn, args);
  if (error) {
    // El mensaje real queda en los logs del servidor; a la página solo llega uno genérico.
    console.error(`[sona] ${fn}:`, error.message);
    throw new Error("No se han podido cargar los datos.");
  }
  return data as T;
}

export async function getKpis(period: PeriodKey, anchor: string) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<KpiRow[]>("api_kpis", { p_period: period, p_anchor: anchor });
}

export async function getSeries(period: PeriodKey, anchor: string) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<SeriesBucket[]>("api_series", { p_period: period, p_anchor: anchor });
}

export async function getTop(entity: TopEntity, period: PeriodKey, anchor: string, limit = 10, offset = 0) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<TopItem[]>("api_top", {
    p_entity: entity, p_period: period, p_anchor: anchor, p_limit: limit, p_offset: offset,
  });
}

export async function getTopInsights(entity: TopEntity, period: PeriodKey, anchor: string) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<TopInsights>("api_top_insights", { p_entity: entity, p_period: period, p_anchor: anchor });
}

export async function getObsession(anchor: string) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<Obsession | null>("api_obsession", { p_anchor: anchor });
}

export async function getPeriodSong(period: "month" | "year", anchor: string) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<PeriodSong | null>("api_period_song", { p_period: period, p_anchor: anchor });
}

export async function getStreaks() {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<Streaks>("api_streaks");
}

export async function getCalendar(from: string, to: string) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<CalendarDay[]>("api_calendar", { p_from: from, p_to: to });
}

export async function getClock(from: string, to: string, filter: "todos" | "laborables" | "finde") {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<ClockCell[]>("api_clock", { p_from: from, p_to: to, p_filter: filter });
}

export async function getFranjas(from: string, to: string, filter: "todos" | "laborables" | "finde") {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<Franja[]>("api_franjas", { p_from: from, p_to: to, p_filter: filter });
}

export async function getUpdatedAt() {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<UpdatedAt>("api_updated_at");
}

// ---------------------------------------------------------------------
// Fase 5 · Obsesión
// ---------------------------------------------------------------------

export async function getObsessionDetail(entity: ObsessionEntity, anchor: string) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<ObsessionDetail | null>("api_obsession_detail", { p_entity: entity, p_anchor: anchor });
}

export async function getObsessionRadar(anchor: string) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<RadarItem[]>("api_obsession_radar", { p_anchor: anchor });
}

export async function getObsessionHistory(entity: ObsessionEntity, by: "week" | "month", today: string) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<ObsessionHistoryItem[]>("api_obsession_history", { p_entity: entity, p_by: by, p_today: today });
}

export async function getLoopRecords() {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<LoopRecord[]>("api_loop_records");
}

// ---------------------------------------------------------------------
// Fase 5 · Descubrir
// ---------------------------------------------------------------------

export async function getDiscoveryKpis(period: PeriodKey, anchor: string) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<DiscoveryKpis>("api_discovery_kpis", { p_period: period, p_anchor: anchor });
}

export async function getDiscoveries(period: PeriodKey, anchor: string, sort: "plays" | "recent") {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<Discovery[]>("api_discoveries", { p_period: period, p_anchor: anchor, p_sort: sort });
}

export async function getDiscoveryRhythm(anchor: string) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<{ month: string; n: number }[]>("api_discovery_rhythm", { p_anchor: anchor });
}

export async function getDiscoveryCohort(year: number) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<DiscoveryCohort>("api_discovery_cohort", { p_year: year });
}

export async function getMissedArtists(today: string) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<MissedArtist[]>("api_missed_artists", { p_today: today });
}

export async function getReturnedArtists(period: PeriodKey, anchor: string) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<ReturnedArtist[]>("api_returned_artists", { p_period: period, p_anchor: anchor });
}

export async function getHiddenGems(anchor: string) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<HiddenGem[]>("api_hidden_gems", { p_anchor: anchor });
}

// ---------------------------------------------------------------------
// Fase 5 · Viaje en el tiempo
// ---------------------------------------------------------------------

export async function getHistoryTotals() {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<HistoryTotals>("api_history_totals");
}

export async function getOnThisDay(today: string, scope: OnThisDayScope) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<OnThisDayItem[]>("api_on_this_day", { p_today: today, p_scope: scope });
}

export async function getYearsOverview(today: string) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<YearSummary[]>("api_years_overview", { p_today: today });
}

export async function getEras() {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<Era[]>("api_eras");
}

export async function getReleaseYears(year: number) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<ReleaseYears>("api_release_years", { p_year: year });
}

export async function getMilestones() {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<Milestones>("api_milestones");
}

// ---------------------------------------------------------------------
// Fase 5 · Géneros
// ---------------------------------------------------------------------

export async function getGenreOverview(period: GenrePeriod, anchor: string) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<GenreOverview>("api_genre_overview", { p_period: period, p_anchor: anchor });
}

export async function getMicrogenres(period: GenrePeriod, anchor: string) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<Microgenre[]>("api_microgenres", { p_period: period, p_anchor: anchor });
}

export async function getGenreFranjas(period: GenrePeriod, anchor: string) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<GenreFranjaRow[]>("api_genre_franjas", { p_period: period, p_anchor: anchor });
}

export async function getGenreRiver(today: string) {
  "use cache: private";
  cacheLife(LIFE);
  return rpc<RiverRow[]>("api_genre_river", { p_today: today });
}

// ---------------------------------------------------------------------
// Fase 6 · Playlists
// ---------------------------------------------------------------------
// SIN caché: tras comprobar o crear una playlist, la página tiene que ver el
// estado nuevo al instante (router.refresh()).

export async function getPlaylistMonths(today: string) {
  return rpc<PlaylistMonth[]>("api_playlist_months", { p_today: today });
}

export async function getMonthlyObsession(month: string, today: string) {
  return rpc<MonthlyObsession>("api_monthly_obsession", { p_month: month, p_today: today });
}

export async function getEraPlaylists() {
  return rpc<EraPlaylist[]>("api_era_playlists");
}

export async function getSpotifyAuthStatus() {
  return rpc<SpotifyAuthStatus>("api_spotify_auth_status");
}

/** "Hoy" en Madrid ("AAAA-MM-DD"), guardado en caché unos minutos.
 *  Leer la hora directamente obligaría a renderizar cada página entera en
 *  cada visita (Next no podría guardarla ni precargarla desde la barra). En
 *  caché, la página se puede precargar y volver a ella es instantáneo. Coste:
 *  justo después de medianoche, "hoy" puede tardar unos minutos en cambiar. */
export async function getToday() {
  "use cache";
  cacheLife({ stale: 300, revalidate: 60, expire: 3600 });
  return DEMO ? DEMO_TODAY : madridToday();
}
