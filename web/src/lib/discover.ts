// Pantalla Descubrir: parámetros, etiquetas y textos. Funciones puras,
// probadas en discover.test.ts.
//
// URL: /descubrir?p=mes&d=2026-10-22&o=recientes
//   p = semana | mes | ano  (por defecto, mes; aquí no hay "día")
//   o = escuchas | recientes (orden de los nuevos; por defecto, escuchas)

import type { PeriodKey } from "@/lib/types";

export const DISCOVER_PERIODS: PeriodKey[] = ["week", "month", "year"];

export function discoverPeriodSlug(p?: string): string {
  return p === "semana" || p === "ano" ? p : "mes";
}

export function parseSort(o?: string): "plays" | "recent" {
  return o === "recientes" ? "recent" : "plays";
}

/** Índice mainstream en palabras (0–100). */
export function mainstreamLabel(score: number): string {
  if (score < 20) return "Muy de nicho";
  if (score < 40) return "De nicho";
  if (score < 60) return "Equilibrado";
  if (score < 80) return "Bastante mainstream";
  return "Muy mainstream";
}

/** Estado de un descubrimiento por días distintos en que sonó. */
export function hookOf(days: number): { text: string; strong: boolean } {
  if (days >= 3) return { text: "● Enganche", strong: true };
  if (days === 2) return { text: "◐ En prueba", strong: false };
  return { text: "○ Una sola vez", strong: false };
}

/** "Tú eres el 6 % de sus escuchas" o, si es menos del 1 %, "1 de cada 2.700 escuchas suyas es tuya". */
export function shareText(myPlays: number, globalPlays: number | null): string | null {
  if (!globalPlays || globalPlays <= 0 || myPlays <= 0) return null;
  const pct = (100 * myPlays) / globalPlays;
  if (pct >= 1) return `Tú eres el ${Math.round(pct).toLocaleString("es-ES")} % de sus escuchas`;
  const n = globalPlays / myPlays;
  // redondeo "humano": 2 cifras significativas
  const mag = 10 ** Math.max(0, Math.floor(Math.log10(n)) - 1);
  const rounded = Math.round(n / mag) * mag;
  return `1 de cada ${rounded.toLocaleString("es-ES", { useGrouping: "always" } as Intl.NumberFormatOptions)} escuchas suyas es tuya`;
}

/** "14 meses", "2 años" a partir de días. */
export function gapText(days: number): string {
  const months = Math.round(days / 30.4);
  if (months < 24) return `${months} meses`;
  const years = Math.round(days / 365);
  return `${years} años`;
}

/** Enlace a Spotify: el artista si sabemos su ID; si no, una búsqueda. */
export function spotifyArtistUrl(name: string, id: string | null): string {
  return id ? `https://open.spotify.com/artist/${id}` : `https://open.spotify.com/search/${encodeURIComponent(name)}`;
}

/** "Descubrimientos de octubre", "… de esta semana", "… de la semana pasada", "… de 2026". */
export function discoverTitle(periodTitle: string): string {
  const lower = periodTitle.charAt(0).toLowerCase() + periodTitle.slice(1);
  return `Descubrimientos de ${lower.startsWith("semana") ? `la ${lower}` : lower}`;
}
