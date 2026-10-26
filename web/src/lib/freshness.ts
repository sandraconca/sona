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
