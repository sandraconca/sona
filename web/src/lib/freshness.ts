import type { UpdatedAt } from "./types";

// Dos ciclos completos sin éxito: margen para una ejecución lenta o un fallo
// transitorio. La fecha de la última canción NO indica si el cron funciona.
export const STALE_AFTER_MS = 30 * 60_000;

export function lastCheckedAt(status: UpdatedAt): string | null {
  return status.sync_checked_at ?? status.analytics_refreshed_at;
}

export function isStale(status: UpdatedAt, now: number): boolean {
  const at = lastCheckedAt(status);
  return !at || !Number.isFinite(Date.parse(at)) || now - Date.parse(at) >= STALE_AFTER_MS;
}

export function dataVersion(status: UpdatedAt): string {
  // También cambia al llegar la medianoche en Madrid, aunque no haya escuchas.
  return `${status.analytics_refreshed_at ?? ""}|${status.today}`;
}

// Aviso de la fuente de escuchas (09/12/2026): ListenBrainz importa los
// scrobbles de Last.fm; si Spotify registra escuchas que no llegan en 3 h, lo
// calcula la sincronización y aquí solo se redacta.
const MADRID_DATE = new Intl.DateTimeFormat("es-ES", { timeZone: "Europe/Madrid", day: "numeric", month: "numeric" });
const MADRID_TIME = new Intl.DateTimeFormat("es-ES", { timeZone: "Europe/Madrid", hour: "2-digit", minute: "2-digit" });

export function sourceAlertText(status: UpdatedAt): string | null {
  const alert = status.source_alert;
  if (!alert) return null;
  const at = alert.last_listen_at ? new Date(alert.last_listen_at) : null;
  const since = at && Number.isFinite(at.getTime())
    ? ` desde el ${MADRID_DATE.format(at)} a las ${MADRID_TIME.format(at)}`
    : "";
  const plays = alert.spotify_plays === 1 ? "1 escucha" : `${alert.spotify_plays} escuchas`;
  return `ListenBrainz no trae escuchas${since}. Spotify ha registrado ${plays} desde entonces.`;
}
