// Cálculos del calendario «Tu año en escuchas» (funciones puras, probadas en
// calendar.test.ts). El componente está en components/resumen/year-calendar.tsx.
import { addDays, periodStart } from "@/lib/period";
import type { CalendarDay } from "@/lib/types";

/**
 * Rango que pinta el calendario: de lunes a domingo, en columnas de semana.
 * Con un año cerrado, las semanas que contienen del 1/1 al 31/12 de ese año;
 * si no, las 53 semanas que terminan hoy.
 */
export function calendarRange(today: string, year: number | null) {
  if (year === null) {
    return { from: periodStart("week", addDays(today, -364)), to: today, first: null, last: today };
  }
  const first = `${year}-01-01`;
  const last = `${year}-12-31`;
  return { from: periodStart("week", first), to: addDays(periodStart("week", last), 6), first, last };
}

/** Mejor racha (días seguidos con alguna escucha) dentro de los días dados. */
export function bestRun(days: CalendarDay[]): { len: number; from: string | null; to: string | null } {
  let best = { len: 0, from: null as string | null, to: null as string | null };
  let len = 0;
  let start = "";
  days.forEach((d, i) => {
    if (d.plays > 0) {
      // Seguida solo si el día anterior de la lista es el de ayer
      if (len > 0 && days[i - 1].date === addDays(d.date, -1)) len += 1;
      else {
        len = 1;
        start = d.date;
      }
      if (len > best.len) best = { len, from: start, to: d.date };
    } else {
      len = 0;
    }
  });
  return best;
}
