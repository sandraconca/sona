// Viaje en el tiempo: parámetros de la URL, fechas en palabras y la frase de
// cada año. Funciones puras, probadas en viaje.test.ts.
//
// URL: /viaje?ventana=semana&ano=2019&edad=2019
//   ventana = dia | semana | mes   ("Tal día como hoy"; por defecto, dia)
//   ano     = año de "Vuelve a un año" (por defecto, el anterior al actual)
//   edad    = año de "¿De qué año es tu música?" (el actual o el elegido en "ano")

import { fmtInt } from "@/lib/format";
import type { GenreGroup } from "@/lib/genres";
import type { OnThisDayScope, YearSummary } from "@/lib/types";

const MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
  "octubre", "noviembre", "diciembre"];
const MONTHS_SHORT = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];

export const SCOPES: { key: OnThisDayScope; label: string; unit: string; empty: string }[] = [
  { key: "dia", label: "Este día", unit: "ese día", empty: "Ese día no sonó nada" },
  { key: "semana", label: "Esta semana", unit: "esa semana", empty: "Esa semana no sonó nada" },
  { key: "mes", label: "Este mes", unit: "ese mes", empty: "Ese mes no sonó nada" },
];

export function parseViajeParams(
  p: { ventana?: string; ano?: string; edad?: string },
  years: number[],
  today: string,
) {
  const current = Number(today.slice(0, 4));
  const scope = SCOPES.find((s) => s.key === p.ventana)?.key ?? "dia";
  const asked = Number(p.ano);
  const fallback = years.includes(current - 1) ? current - 1 : years[years.length - 1] ?? current;
  const year = years.includes(asked) ? asked : fallback;
  const ageYear = Number(p.edad) === year ? year : current;
  return { scope, year, ageYear, current };
}

/** "17 de julio de 2017" */
export function longDate(iso: string, withYear = true): string {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return `${d} de ${MONTHS[m - 1]}${withYear ? ` de ${y}` : ""}`;
}

/** "17 jul 2017" */
export function shortDate(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return `${d} ${MONTHS_SHORT[m - 1]} ${y}`;
}

/** "jul 2017" */
export function monthYearShort(iso: string): string {
  const [y, m] = iso.slice(0, 10).split("-").map(Number);
  return `${MONTHS_SHORT[m - 1]} ${y}`;
}

/** "9 años y 3 meses" desde la primera escucha. */
export function sinceText(fromIso: string, today: string): string {
  const [y1, m1, d1] = fromIso.slice(0, 10).split("-").map(Number);
  const [y2, m2, d2] = today.split("-").map(Number);
  let months = (y2 - y1) * 12 + (m2 - m1) - (d2 < d1 ? 1 : 0);
  if (months < 0) months = 0;
  const y = Math.floor(months / 12);
  const m = months % 12;
  const yt = y === 1 ? "1 año" : `${y} años`;
  const mt = m === 1 ? "1 mes" : `${m} meses`;
  if (y === 0) return mt;
  return m === 0 ? yt : `${yt} y ${mt}`;
}

/** Duración de una era: "2 años", "3 años y 6 meses". Una era cerrada acaba el
 *  último día de un mes (cuenta entero); la actual, hasta hoy. */
export function eraDuration(from: string, to: string | null, today: string): string {
  if (!to) return sinceText(from, today);
  const [y1, m1] = from.split("-").map(Number);
  const [y2, m2] = to.split("-").map(Number);
  const months = (y2 - y1) * 12 + (m2 - m1) + 1;
  const y = Math.floor(months / 12);
  const m = months % 12;
  const yt = y === 1 ? "1 año" : `${y} años`;
  const mt = m === 1 ? "1 mes" : `${m} meses`;
  return y === 0 ? mt : m === 0 ? yt : `${yt} y ${mt}`;
}

/** Meses que dura una era (para el ancho de su tramo en la línea de tiempo). */
export function eraMonths(from: string, to: string | null, today: string): number {
  const [y1, m1, d1] = from.split("-").map(Number);
  const [y2, m2, d2] = (to ?? today).split("-").map(Number);
  return Math.max(1, (y2 - y1) * 12 + (m2 - m1) + (d2 - d1 + 1) / 31);
}

/** "hace 1 año", "hace 3 años" */
export function agoText(year: number, current: number): string {
  const n = current - year;
  return n === 1 ? "hace 1 año" : `hace ${n} años`;
}

/** Introducción de "Tal día como hoy". */
export function onThisDayIntro(scope: OnThisDayScope, today: string): string {
  const day = longDate(today, false);
  if (scope === "semana") return `Lo que más sonó en la semana del ${day} de cada año.`;
  if (scope === "mes") return `Tu canción más escuchada de cada ${MONTHS[Number(today.slice(5, 7)) - 1]}.`;
  return `Lo que más sonó un ${day} en cada uno de tus años.`;
}

/** "Lorde, Love of Lesbian y Sofi Tukker" */
export function joinNames(names: string[]): string {
  if (names.length <= 1) return names[0] ?? "";
  return `${names.slice(0, -1).join(", ")} y ${names[names.length - 1]}`;
}

// ---------------------------------------------------------------------
// La frase de cada año
// ---------------------------------------------------------------------
// Se eligen, como mucho, dos frases cortas de una lista con prioridad:
//   A · lo que hace especial al año frente a los demás (un récord, su género,
//       un cambio fuerte de escuchas), o el contexto (primer año, año en curso);
//   B · la historia de su artista nº 1 (domina como nunca, llega, repite, vuelve);
//   C · si no hay A, la canción que más veces pusiste en un solo día.
// Se compara con los años completos: el primero (empieza en julio de 2017) y el
// año en curso no cuentan para los récords "a la baja", y para los "al alza"
// solo si ya los han batido.

const ADJ: Record<Exclude<GenreGroup, "resto">, string> = {
  indie: "indie", pop: "pop", electronica: "electrónico", folk: "folk", rock: "rockero", latina: "latino",
};

/** Una de cada cuántas escuchas fue del artista nº 1 (redondeado). */
export function oneIn(part: number, total: number): number {
  return Math.max(1, Math.round(total / part));
}

function groupShare(y: YearSummary, g: GenreGroup): number {
  const tot = Object.values(y.mix).reduce((a, b) => a + (b ?? 0), 0);
  return tot ? (100 * (y.mix[g] ?? 0)) / tot : 0;
}

export function yearLine(year: number, all: YearSummary[], today: string): string {
  const sorted = [...all].sort((a, b) => a.year - b.year);
  const i = sorted.findIndex((y) => y.year === year);
  if (i < 0) return "";
  const y = sorted[i];
  const current = Number(today.slice(0, 4));
  const isFirst = i === 0;
  const isCurrent = y.year === current;
  const complete = sorted.filter((x, k) => k > 0 && x.year !== current);   // años completos
  const prev = sorted[i - 1];
  const prevComplete = prev && prev !== sorted[0];

  const isMax = (f: (x: YearSummary) => number | null) => {
    const v = f(y);
    if (v === null || isFirst) return false;
    return complete.every((x) => x === y || (f(x) ?? -1) < v) && (!isCurrent || complete.length > 0);
  };
  const isMin = (f: (x: YearSummary) => number) =>
    !isFirst && !isCurrent && complete.length > 1 && complete.every((x) => x === y || f(x) > f(y));

  // A · lo que hace especial al año
  let a: string | null = null;
  if (isFirst) {
    a = `Tus primeros meses de datos: empezaste a registrar escuchas el ${longDate(y.first_day, false)}.`;
  } else if (isMax((x) => x.plays)) {
    a = isCurrent ? `Ya es tu año con más escuchas: ${fmtInt(y.plays)}.` : `Tu año con más escuchas: ${fmtInt(y.plays)}.`;
  } else if (isMax((x) => x.discoveries)) {
    a = `El año en que más artistas nuevos descubriste: ${fmtInt(y.discoveries)}.`;
  } else if (isMax((x) => x.artists)) {
    a = `Nunca escuchaste a tantos artistas distintos: ${fmtInt(y.artists)}.`;
  } else {
    // Su género: el grupo en el que este año marca su máximo (con ≥ 20 %)
    const peak = (Object.keys(ADJ) as (keyof typeof ADJ)[])
      .map((g) => ({ g, pct: groupShare(y, g) }))
      .filter(({ g, pct }) => pct >= 20 && sorted.every((x) => x === y || groupShare(x, g) < pct))
      .sort((p, q) => q.pct - p.pct)[0];
    if (peak) {
      a = `Tu año más ${ADJ[peak.g]}: ${Math.round(peak.pct)} % de lo que escuchaste.`;
    } else if (isMin((x) => x.plays)) {
      a = `Tu año más tranquilo: ${fmtInt(y.plays)} escuchas.`;
    } else if (prevComplete && !isCurrent) {
      const pct = Math.round((100 * (y.plays - prev.plays)) / prev.plays);
      if (Math.abs(pct) >= 25) a = `${Math.abs(pct)} % ${pct > 0 ? "más" : "menos"} escuchas que en ${prev.year}.`;
    }
  }
  if (isCurrent) a = a ? `Año en curso. ${a}` : "Año en curso.";

  // B · su artista nº 1
  const top = y.top_artist;
  const k = oneIn(top.plays, y.plays);
  const shareOf = (x: YearSummary) => x.top_artist.plays / x.plays;
  const earlier = sorted.slice(0, i).filter((x) => x.top_artist.artist_key === top.artist_key);
  let streak = 1;
  for (let j = i - 1; j >= 0 && sorted[j].top_artist.artist_key === top.artist_key; j--) streak++;
  let b: string;
  if (sorted.length > 2 && sorted.every((x) => x === y || shareOf(x) < shareOf(y))) {
    b = `${top.name} sonó 1 de cada ${k} escuchas: nadie ha mandado tanto en un año.`;
  } else if (isFirst) {
    b = `Tu primer nº 1: ${top.name}.`;
  } else if (streak >= 2) {
    b = `${top.name} sigue de nº 1, ${streak} años seguidos: 1 de cada ${k} escuchas.`;
  } else if (earlier.length > 0) {
    b = `${top.name} vuelve a tu nº 1, como en ${earlier[earlier.length - 1].year}.`;
  } else {
    b = `${top.name} llega a tu nº 1 por primera vez: 1 de cada ${k} escuchas.`;
  }

  // C · solo si no hay A: la canción que más veces pusiste en un día
  const sd = y.song_day;
  const c = !a && sd.plays >= 8 ? `El ${longDate(sd.date, false)} pusiste «${sd.name}» ${sd.plays} veces.` : null;

  return [a, b, c].filter(Boolean).join(" ");
}

/** "De tus 20 artistas top de 2019, 7 siguen sonando este año."
 *  Siguen sonando = 10 escuchas o más en lo que va de año; en el año en curso,
 *  5 o más en los últimos 90 días (lo calcula la base). */
export function survivorsText(y: YearSummary, current: number): string {
  const n = y.top20;
  const alive = y.top20_alive;
  if (y.year === current) {
    return alive === n
      ? `Tus ${n} artistas top de este año siguen sonando todos en los últimos 3 meses.`
      : `De tus ${n} artistas top de este año, ${alive} ${alive === 1 ? "sigue" : "siguen"} sonando en los últimos 3 meses.`;
  }
  if (alive === 0) return `De tus ${n} artistas top de ${y.year}, ninguno ha sonado este año.`;
  if (alive === n) return `Tus ${n} artistas top de ${y.year} siguen sonando todos este año.`;
  return `De tus ${n} artistas top de ${y.year}, ${alive} ${alive === 1 ? "sigue" : "siguen"} sonando este año.`;
}

// ---------------------------------------------------------------------
// ¿De qué año es tu música?
// ---------------------------------------------------------------------

export const AGE_FROM = 1975;   // la primera barra junta todo lo anterior

/** Barras del histograma: de AGE_FROM (con lo anterior) al año de escucha, en % de lo fechado. */
export function ageBars(bins: { y: number; plays: number }[], year: number): { y: number; pct: number; label: string }[] {
  const total = bins.reduce((a, b) => a + b.plays, 0) || 1;
  const out: { y: number; pct: number; label: string }[] = [];
  for (let y = AGE_FROM; y <= year; y++) {
    const plays = bins.filter((b) => (y === AGE_FROM ? b.y <= y : b.y === y)).reduce((a, b) => a + b.plays, 0);
    out.push({ y, pct: (100 * plays) / total, label: y === AGE_FROM ? `${AGE_FROM} o antes` : String(y) });
  }
  return out;
}

/** Frase bajo el título de "¿De qué año es tu música?". */
export function ageLine(
  year: number,
  current: number,
  median: number | null,
  oldest: { name: string; release_year: number } | null,
  currentMedian: number | null,
): string {
  if (median === null) return `No hay fechas de lanzamiento suficientes para ${year}.`;
  if (year === current) {
    const old = oldest ? ` Tu canción más antigua de ${year}: «${oldest.name}», de ${oldest.release_year}.` : "";
    return `La mitad de lo que escuchas este año salió en ${median} o después.${old}`;
  }
  const base = `En ${year} la mitad de lo que escuchabas había salido en ${median} o después`;
  if (currentMedian === null) return `${base}.`;
  const then = year - median;               // "edad" de tu música entonces y ahora
  const now = current - currentMedian;
  if (then < now) return `${base}: escuchabas música más reciente que hoy.`;
  if (then > now) return `${base}: hoy escuchas música más reciente que entonces.`;
  return `${base}, igual de reciente que hoy.`;
}
