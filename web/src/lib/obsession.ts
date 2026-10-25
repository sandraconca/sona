// Pantalla Obsesión: parámetros de la URL, textos y métricas de la
// "obsesión típica". Funciones puras, probadas en obsession.test.ts.
//
// URL: /obsesion?k=artista&h=semana
//   k = cancion | artista | album   (por defecto, cancion)
//   h = mes | semana                 (agrupar el historial; por defecto, mes)

import type { ObsessionDetail, ObsessionEntity } from "@/lib/types";

export const KINDS: { key: ObsessionEntity; slug: string; label: string }[] = [
  { key: "track", slug: "cancion", label: "Canción" },
  { key: "artist", slug: "artista", label: "Artista" },
  { key: "album", slug: "album", label: "Álbum" },
];

export function parseObsessionParams(k?: string, h?: string) {
  const kind = KINDS.find((x) => x.slug === k)?.key ?? "track";
  const by: "week" | "month" = h === "semana" ? "week" : "month";
  return { kind, by };
}

export function kindSlug(kind: ObsessionEntity) {
  return KINDS.find((x) => x.key === kind)!.slug;
}

const MONTHS_SHORT = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
const WEEKDAYS = ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"];

const MONTHS_LONG = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
  "octubre", "noviembre", "diciembre"];

/** "19 – 25 de octubre de 2026" · "28 de septiembre – 4 de octubre de 2026" */
export function dateRange(from: string, to: string): string {
  const [y1, m1, d1] = from.split("-").map(Number);
  const [y2, m2, d2] = to.split("-").map(Number);
  if (y1 !== y2) return `${d1} de ${MONTHS_LONG[m1 - 1]} de ${y1} – ${d2} de ${MONTHS_LONG[m2 - 1]} de ${y2}`;
  if (m1 !== m2) return `${d1} de ${MONTHS_LONG[m1 - 1]} – ${d2} de ${MONTHS_LONG[m2 - 1]} de ${y2}`;
  return `${d1} – ${d2} de ${MONTHS_LONG[m2 - 1]} de ${y2}`;
}

/** "2 oct" */
export function shortDay(iso: string): string {
  const [, m, d] = iso.split("-").map(Number);
  return `${d} ${MONTHS_SHORT[m - 1]}`;
}

/** "oct", o "nov 2025" si no es del año de referencia */
export function shortMonth(iso: string, refYear: number): string {
  const [y, m] = iso.split("-").map(Number);
  return `${MONTHS_SHORT[m - 1]}${y !== refYear ? ` ${y}` : ""}`;
}

/** Estado en el panel: símbolo + texto + día ("▲ Sigue subiendo · día 23"). */
export function trendLabel(o: Pick<ObsessionDetail, "trend" | "day_n">): string {
  const t = o.trend === "up" ? "▲ Sigue subiendo" : o.trend === "down" ? "▼ Bajando" : "= Se mantiene alta";
  return `${t} · día ${o.day_n}`;
}

/** Frase bajo el título: escuchas seguidas / días seguidos / canciones del álbum, y la franja. */
export function obsessionLine(o: ObsessionDetail): string {
  const parts: string[] = [];
  if (o.entity === "track" && o.extra.max_streak && o.extra.max_streak >= 2 && o.extra.max_streak_date) {
    const dow = new Date(`${o.extra.max_streak_date}T12:00:00Z`).getUTCDay();
    parts.push(`El ${WEEKDAYS[dow]} la pusiste ${o.extra.max_streak} veces seguidas.`);
  }
  if (o.entity === "artist" && o.extra.days_in_a_row && o.extra.days_in_a_row >= 2) {
    parts.push(`Llevas ${o.extra.days_in_a_row} días seguidos escuchando a ${o.name}.`);
  }
  if (o.entity === "album" && o.extra.tracks_heard) {
    const { tracks_heard: heard, total_tracks: total } = o.extra;
    parts.push(
      total && heard >= total ? "Has escuchado el álbum entero."
        : total ? `Has escuchado ${heard} de sus ${total} canciones.`
        : `Has escuchado ${heard} de sus canciones.`,
    );
  }
  if (o.franja && o.franja_pct) {
    parts.push(`El ${o.franja_pct} % de sus escuchas del último mes son por la ${o.franja}.`);
  }
  return parts.join(" ");
}

/** Métricas de la obsesión típica a partir de su curva (mediana normalizada, 1 = pico):
 *  día del pico, días desde el pico hasta caer a la mitad y hasta caer al 25 %. */
export function typicalMetrics(curve: number[]) {
  const peak = curve.indexOf(Math.max(...curve));
  const after = (limit: number) => {
    const i = curve.findIndex((v, j) => j > peak && v < limit);
    return i === -1 ? null : i;
  };
  const half = after(0.5);
  const quarter = after(0.25);
  return {
    peakDay: peak,
    halfAfterPeak: half === null ? null : half - peak,
    lasts: quarter,   // días desde la primera escucha hasta caer por debajo del 25 %
  };
}

/** ¿Cómo va esta obsesión frente a la típica? Compara su semana móvil de hoy,
 *  relativa a su propio pico, con la de la típica el mismo día. */
export function versusTypical(daily: number[], firstIndex: number, curve: number[]): "above" | "below" | "similar" | null {
  if (firstIndex < 0) return null;
  const rolling = daily.map((_, i) => daily.slice(Math.max(firstIndex, i - 6), i + 1).reduce((a, b) => a + b, 0));
  const own = rolling.slice(firstIndex);
  const peak = Math.max(...own);
  if (!peak) return null;
  const day = own.length - 1;
  if (day >= curve.length) return null;
  const mine = own[day] / peak;
  const typical = curve[day];
  if (mine > typical + 0.15) return "above";
  if (mine < typical - 0.15) return "below";
  return "similar";
}
