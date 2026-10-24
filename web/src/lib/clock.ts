// Pantalla Reloj: filtro de días, serie por hora, niveles del mapa de calor y
// frase destacada. Funciones puras (sin React ni red), probadas en clock.test.ts.
//
// URL: /reloj?f=laborables   (f = todos | laborables | finde; por defecto, todos)
// Los días van de 1 = lunes a 7 = domingo (isodow, como en la base).

import type { ClockCell } from "@/lib/types";

export type DayFilter = "todos" | "laborables" | "finde";

export const FILTERS: { key: DayFilter; label: string }[] = [
  { key: "todos", label: "Todos los días" },
  { key: "laborables", label: "Laborables" },
  { key: "finde", label: "Fin de semana" },
];

export const DAY_SHORT = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"];
const DAY_LONG = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"];

/** Días que se analizan (los últimos 90, hoy incluido). */
export const WINDOW_DAYS = 90;

export function parseFilter(f?: string): DayFilter {
  return f === "laborables" || f === "finde" ? f : "todos";
}

export function inFilter(dow: number, filter: DayFilter): boolean {
  if (filter === "laborables") return dow <= 5;
  if (filter === "finde") return dow >= 6;
  return true;
}

/** Escuchas por hora como media por día (solo los días del filtro).
 *  Cada celda trae cuántos días de ese tipo hubo (days): media = Σ escuchas / Σ días. */
export function hourlySeries(cells: ClockCell[], filter: DayFilter): number[] {
  const plays = new Array(24).fill(0);
  const days = new Array(24).fill(0);
  for (const c of cells) {
    if (!inFilter(c.dow, filter)) continue;
    plays[c.hour] += c.plays;
    days[c.hour] += c.days;
  }
  return plays.map((p, h) => (days[h] ? p / days[h] : 0));
}

/** Índice del valor más alto (la hora punta). */
export function peakIndex(values: number[]): number {
  return values.reduce((best, v, i) => (v > values[best] ? i : best), 0);
}

/** Umbrales de nivel del mapa de calor: cuartiles de las celdas con escuchas. */
export function heatThresholds(cells: ClockCell[]): number[] {
  const v = cells.map((c) => c.avg_plays).filter((x) => x > 0).sort((a, b) => a - b);
  if (!v.length) return [Infinity, Infinity, Infinity];
  const q = (f: number) => v[Math.min(v.length - 1, Math.floor(f * v.length))];
  return [q(0.25), q(0.5), q(0.75)];
}

export function heatLevel(value: number, t: number[]): number {
  if (value <= 0) return 0;
  if (value <= t[0]) return 1;
  if (value <= t[1]) return 2;
  if (value <= t[2]) return 3;
  return 4;
}

/** Franja del día de una hora (las mismas de analytics.franjas). */
export function franjaOf(hour: number): string {
  if (hour < 6) return "madrugada";
  if (hour < 14) return "mañana";
  if (hour < 21) return "tarde";
  return "noche";
}

/** "La tarde del viernes es tu momento más intenso de la semana." */
export function heatInsight(cells: ClockCell[], filter: DayFilter): string {
  const candidates = cells.filter((c) => inFilter(c.dow, filter) && c.avg_plays > 0);
  if (!candidates.length) return "Todavía no hay escuchas en estos días.";
  const top = candidates.reduce((a, b) => (b.avg_plays > a.avg_plays ? b : a));
  const where = filter === "laborables" ? "entre semana" : filter === "finde" ? "del fin de semana" : "de la semana";
  return `La ${franjaOf(top.hour)} del ${DAY_LONG[top.dow - 1]} es tu momento más intenso ${where}.`;
}

export const pad2 = (n: number) => String(n).padStart(2, "0");
