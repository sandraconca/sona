// Periodos y fechas en hora de Madrid. Funciones puras (sin React ni red),
// probadas en period.test.ts.
//
// Las fechas viajan como texto "AAAA-MM-DD" y se operan en UTC para que el
// huso horario del servidor no influya: el "hoy" se calcula una vez en hora
// de Madrid y el resto es aritmética de calendario.

import { DEMO, DEMO_DEFAULT_WEEK, DEMO_FIRST_DAY } from "@/lib/demo-config";
import type { PeriodKey } from "@/lib/types";

export const PERIODS: { key: PeriodKey; slug: string; label: string; short: string }[] = [
  { key: "day", slug: "dia", label: "Día", short: "D" },
  { key: "week", slug: "semana", label: "Semana", short: "S" },
  { key: "month", slug: "mes", label: "Mes", short: "M" },
  { key: "year", slug: "ano", label: "Año", short: "A" },
];

const MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
  "octubre", "noviembre", "diciembre"];
const MONTHS_SHORT = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
const WEEKDAYS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"];
export const WEEKDAY_INITIALS = ["L", "M", "X", "J", "V", "S", "D"];

const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

// ---------------------------------------------------------------------
// Fechas "AAAA-MM-DD"
// ---------------------------------------------------------------------

function toDate(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

function toIso(d: Date): string {
  return d.toISOString().slice(0, 10);
}

export function addDays(iso: string, n: number): string {
  const d = toDate(iso);
  d.setUTCDate(d.getUTCDate() + n);
  return toIso(d);
}

function parts(iso: string) {
  const d = toDate(iso);
  return { y: d.getUTCFullYear(), m: d.getUTCMonth(), d: d.getUTCDate(), dow: (d.getUTCDay() + 6) % 7 }; // 0 = lunes
}

/** Fecha de hoy en Madrid, como "AAAA-MM-DD". */
export function madridToday(now: Date = new Date()): string {
  const f = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Madrid", year: "numeric", month: "2-digit", day: "2-digit" });
  return f.format(now); // en-CA formatea como 2026-10-23
}

export function isIsoDate(s: string | undefined | null): s is string {
  if (!s || !/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
  return toIso(toDate(s)) === s; // rechaza 2026-02-30
}

// ---------------------------------------------------------------------
// Periodos
// ---------------------------------------------------------------------

export function periodFromSlug(slug: string | undefined): PeriodKey {
  return PERIODS.find((p) => p.slug === slug)?.key ?? "week";
}

export function slugOf(period: PeriodKey): string {
  return PERIODS.find((p) => p.key === period)!.slug;
}

/** Primer día del periodo que contiene `anchor`. */
export function periodStart(period: PeriodKey, anchor: string): string {
  const { y, m, dow } = parts(anchor);
  switch (period) {
    case "day":
      return anchor;
    case "week":
      return addDays(anchor, -dow);
    case "month":
      return toIso(new Date(Date.UTC(y, m, 1)));
    case "year":
      return toIso(new Date(Date.UTC(y, 0, 1)));
  }
}

/** Último día (incluido) del periodo que contiene `anchor`. */
export function periodEnd(period: PeriodKey, anchor: string): string {
  const { y, m } = parts(anchor);
  switch (period) {
    case "day":
      return anchor;
    case "week":
      return addDays(periodStart("week", anchor), 6);
    case "month":
      return toIso(new Date(Date.UTC(y, m + 1, 0)));
    case "year":
      return toIso(new Date(Date.UTC(y, 11, 31)));
  }
}

export function isCurrent(period: PeriodKey, anchor: string, today: string): boolean {
  return periodStart(period, anchor) === periodStart(period, today);
}

/** Ancla del periodo anterior (-1) o siguiente (+1). null si el siguiente es futuro. */
export function shiftPeriod(period: PeriodKey, anchor: string, dir: -1 | 1, today: string): string | null {
  const start = periodStart(period, anchor);
  let next: string;
  if (period === "day") next = addDays(start, dir);
  else if (period === "week") next = addDays(start, 7 * dir);
  else {
    const { y, m } = parts(start);
    next = period === "month" ? toIso(new Date(Date.UTC(y, m + dir, 1))) : toIso(new Date(Date.UTC(y + dir, 0, 1)));
  }
  if (dir === 1 && next > today) return null;
  return next;
}

/** Destino de la flecha «anterior»: en la demo, null si ese periodo termina antes del primer día con datos. */
export function prevNavAnchor(period: PeriodKey, anchor: string, today: string): string | null {
  const prev = shiftPeriod(period, anchor, -1, today);
  if (prev && DEMO && periodEnd(period, prev) < DEMO_FIRST_DAY) return null;
  return prev;
}

/** Lee ?p= y ?d= de la URL. Fechas inválidas o futuras → hoy. */
export function parsePeriodParams(p: string | undefined, d: string | undefined, today: string) {
  const period = periodFromSlug(p);
  // Demo: una fecha de un periodo que termina antes del primer día con datos → hoy;
  // la vista Semana sin fecha abre la del 22 al 28/12/2025
  const valid = isIsoDate(d) && d <= today && !(DEMO && periodEnd(period, d) < DEMO_FIRST_DAY);
  const anchor = valid ? d : DEMO && period === "week" ? DEMO_DEFAULT_WEEK : today;
  return { period, anchor };
}

// ---------------------------------------------------------------------
// Textos
// ---------------------------------------------------------------------

export function dayMonth(iso: string, withYear: boolean): string {
  const { y, m, d } = parts(iso);
  return `${d} de ${MONTHS[m]}${withYear ? ` de ${y}` : ""}`;
}

function rangeText(from: string, to: string): string {
  const a = parts(from);
  const b = parts(to);
  if (from === to) return dayMonth(from, true);
  if (a.y !== b.y) return `${dayMonth(from, true)} – ${dayMonth(to, true)}`;
  if (a.m !== b.m) return `${dayMonth(from, false)} – ${dayMonth(to, true)}`;
  return `${a.d} – ${b.d} de ${MONTHS[b.m]} de ${b.y}`;
}

/** Título grande: "Esta semana", "Octubre", "2026", "Hoy"… */
export function periodTitle(period: PeriodKey, anchor: string, today: string): string {
  const { y, m } = parts(anchor);
  const sameYear = y === parts(today).y;
  switch (period) {
    case "day":
      if (anchor === today) return "Hoy";
      if (anchor === addDays(today, -1)) return "Ayer";
      return cap(dayMonth(anchor, !sameYear));
    case "week": {
      if (isCurrent("week", anchor, today)) return "Esta semana";
      const start = periodStart("week", anchor);
      if (start === addDays(periodStart("week", today), -7)) return "Semana pasada";
      const s = parts(start);
      return `Semana del ${s.d} ${MONTHS_SHORT[s.m]}${s.y !== parts(today).y ? ` ${s.y}` : ""}`;
    }
    case "month":
      return `${cap(MONTHS[m])}${sameYear ? "" : ` ${y}`}`;
    case "year":
      return String(y);
  }
}

/** Etiqueta de rango (se muestra en versalitas). */
export function rangeLabel(period: PeriodKey, anchor: string, today: string): string {
  const start = periodStart(period, anchor);
  const end = periodEnd(period, anchor);
  const current = isCurrent(period, anchor, today);
  switch (period) {
    case "day": {
      const { y, dow } = parts(anchor);
      return `${cap(WEEKDAYS[dow])}, ${dayMonth(anchor, y !== parts(today).y)}`;
    }
    case "week":
      return rangeText(start, end);
    case "month":
      return rangeText(start, current ? today : end);
    case "year":
      return current ? `1 de enero – ${dayMonth(today, false)}` : rangeText(start, end);
  }
}

/** Versión corta para el móvil: "13 – 19 oct 2026". */
export function rangeLabelShort(period: PeriodKey, anchor: string, today: string): string {
  const start = periodStart(period, anchor);
  const end = period === "week" || !isCurrent(period, anchor, today) ? periodEnd(period, anchor) : today;
  const a = parts(start);
  const b = parts(end);
  if (period === "day") return `${b.d} ${MONTHS_SHORT[b.m]} ${b.y}`;
  if (a.m === b.m && a.y === b.y) return `${a.d} – ${b.d} ${MONTHS_SHORT[b.m]} ${b.y}`;
  if (a.y === b.y) return `${a.d} ${MONTHS_SHORT[a.m]} – ${b.d} ${MONTHS_SHORT[b.m]} ${b.y}`;
  return `${a.d} ${MONTHS_SHORT[a.m]} ${a.y} – ${b.d} ${MONTHS_SHORT[b.m]} ${b.y}`;
}

/** "vs. semana anterior", "vs. septiembre", "vs. 2025 a esta fecha"… */
export function comparisonLabel(period: PeriodKey, anchor: string, today: string): string {
  const current = isCurrent(period, anchor, today);
  const prev = shiftPeriod(period, anchor, -1, today)!;
  switch (period) {
    case "day":
      return current ? "vs. ayer a esta hora" : "vs. el día anterior";
    case "week":
      return current ? "vs. semana anterior a esta hora" : "vs. semana anterior";
    case "month":
      return `vs. ${MONTHS[parts(prev).m]}${current ? " a esta fecha" : ""}`;
    case "year":
      return `vs. ${parts(prev).y}${current ? " a esta fecha" : ""}`;
  }
}

/** Tras la cifra del periodo anterior en los KPIs: "573 la semana anterior",
 *  "1.813 en septiembre a estas alturas", "87 ayer a esta hora"… */
export function prevPeriodLabel(period: PeriodKey, anchor: string, today: string): string {
  const current = isCurrent(period, anchor, today);
  const prev = shiftPeriod(period, anchor, -1, today)!;
  switch (period) {
    case "day":
      return current ? "ayer a esta hora" : "el día anterior";
    case "week":
      // (en la semana en curso también se compara "a esta hora"; lo dice el
      // texto emergente, que usa comparisonLabel, para que la línea quepa)
      return "la semana anterior";
    case "month":
      return `en ${MONTHS[parts(prev).m]}${current ? " a estas alturas" : ""}`;
    case "year":
      return `en ${parts(prev).y}${current ? " a esta fecha" : ""}`;
  }
}

/** Leyendas de la serie actual y anterior. */
export function seriesLegend(period: PeriodKey, anchor: string, today: string): { cur: string; prev: string } {
  const title = periodTitle(period, anchor, today);
  const prev = shiftPeriod(period, anchor, -1, today)!;
  switch (period) {
    case "day":
      return { cur: title, prev: "Día anterior" };
    case "week":
      return { cur: title, prev: "Semana anterior" };
    case "month":
      return { cur: title, prev: cap(MONTHS[parts(prev).m]) };
    case "year":
      return { cur: title, prev: String(parts(prev).y) };
  }
}

/** Etiqueta de cada barra de la serie y su nombre largo (para lectores de pantalla). */
export function bucketLabel(period: PeriodKey, startIso: string): { short: string; long: string } {
  const date = startIso.slice(0, 10);
  const { m, d, dow } = parts(date);
  switch (period) {
    case "day": {
      const h = Number(startIso.slice(11, 13));
      return { short: String(h), long: `${h} h` };
    }
    case "week":
      return { short: WEEKDAY_INITIALS[dow], long: cap(WEEKDAYS[dow]) };
    case "month":
      return { short: String(d), long: `${d} de ${MONTHS[m]}` };
    case "year":
      return { short: MONTHS_SHORT[m].charAt(0).toUpperCase(), long: cap(MONTHS[m]) };
  }
}

/** Frase del día / hora / mes con más escuchas. */
export function peakSentence(period: PeriodKey, startIso: string, plays: number, isPast: boolean): string {
  const { long } = bucketLabel(period, startIso);
  const n = `${plays.toLocaleString("es-ES", { useGrouping: "always" } as Intl.NumberFormatOptions)} escuchas`;
  const verb = isPast ? "fue" : "es, de momento,";
  switch (period) {
    case "day":
      return `A las ${long} ${verb} tu hora más musical: ${n}.`;
    case "week":
      return `El ${long.toLowerCase()} ${verb} tu día más musical: ${n}.`;
    case "month":
      return `El ${long} ${verb} tu día más musical: ${n}.`;
    case "year":
      return `${long} ${verb} tu mes más musical: ${n}.`;
  }
}

/** Nombre del mes abreviado (para el calendario anual). */
export function monthShort(iso: string): string {
  return MONTHS_SHORT[parts(iso).m];
}

/** "marzo" (nombre del mes en minúscula). */
export function monthName(iso: string): string {
  return MONTHS[parts(iso).m];
}

export function monthYearLong(iso: string): string {
  const { y, m } = parts(iso);
  return `${MONTHS[m]} de ${y}`;
}

/** "Lunes, 20 de octubre de 2026" (textos alternativos del calendario). */
export function dayLong(iso: string): string {
  return `${cap(WEEKDAYS[parts(iso).dow])}, ${dayMonth(iso, true)}`;
}
