// Pantalla Géneros: parámetros de la URL, repartos por grupo y las frases
// (titular del periodo, ficha de un grupo, tu día en géneros). Funciones
// puras, probadas en generos.test.ts.
//
// URL: /generos?p=mes&d=2026-10-22&g=electronica&rio=pct
//   p   = semana | mes | ano | siempre   (por defecto, mes)
//   g   = grupo de la ficha (por defecto, el nº 1 del periodo)
//   rio = pct para ver el río en porcentaje (por defecto, en escuchas)

import { fmtInt } from "@/lib/format";
import { GROUPS, groupOf, type GenreGroup } from "@/lib/genres";
import type { GenreFranjaRow, PeriodKey } from "@/lib/types";

export const GENRE_PERIODS: PeriodKey[] = ["week", "month", "year"];

/** Los 12 macrogéneros que cuentan para la variedad ("Sin género" no), con su nombre corto. */
export const MACROS: { macro: string; short: string }[] = [
  { macro: "Pop", short: "pop" },
  { macro: "Indie y alternativa", short: "indie" },
  { macro: "Rock y punk", short: "rock" },
  { macro: "Electrónica y baile", short: "electrónica" },
  { macro: "Hip hop y rap", short: "hip hop" },
  { macro: "R&B, soul y jazz", short: "R&B" },
  { macro: "Folk, country y cantautor", short: "folk" },
  { macro: "Latina, urbana y flamenco", short: "música latina" },
  { macro: "Ambient, experimental y clásica", short: "ambient" },
  { macro: "Bandas sonoras y musicales", short: "bandas sonoras" },
  { macro: "Reggae y músicas del mundo", short: "reggae" },
  { macro: "Otros", short: "otros" },
];

export const FRANJAS = [
  { n: 1, name: "Madrugada", hours: "00 – 06 h", when: "de madrugada" },
  { n: 2, name: "Mañana", hours: "06 – 14 h", when: "por la mañana" },
  { n: 3, name: "Tarde", hours: "14 – 21 h", when: "por la tarde" },
  { n: 4, name: "Noche", hours: "21 – 24 h", when: "por la noche" },
] as const;

// Con artículo, para las frases ("el indie", "la electrónica")
const WITH_ART: Record<GenreGroup, string> = {
  indie: "el indie", pop: "el pop", electronica: "la electrónica", folk: "el folk", rock: "el rock",
  latina: "la música latina", resto: "el resto de géneros",
};

export function withArticle(g: GenreGroup, capital = false): string {
  const s = WITH_ART[g];
  return capital ? s.charAt(0).toUpperCase() + s.slice(1) : s;
}

/** "al pop", "a la electrónica" */
function toArticle(g: GenreGroup): string {
  const s = WITH_ART[g];
  return s.startsWith("el ") ? `al ${s.slice(3)}` : `a ${s}`;
}

export function parseGenreParams(p?: string, g?: string, rio?: string) {
  const all = p === "siempre";
  const slug = all ? undefined : p === "semana" || p === "ano" ? p : "mes";
  const group = GROUPS.find((x) => x.key === g)?.key ?? null;
  return { all, slug, group, river: rio === "pct" ? ("pct" as const) : ("abs" as const) };
}

/** Escuchas por grupo (en el orden de GROUPS) y su %. */
export function groupShares(mix: Record<string, number>): { key: GenreGroup; plays: number; pct: number }[] {
  const acc = new Map<GenreGroup, number>(GROUPS.map((x) => [x.key, 0]));
  for (const [macro, n] of Object.entries(mix)) acc.set(groupOf(macro), acc.get(groupOf(macro))! + n);
  const tot = [...acc.values()].reduce((a, b) => a + b, 0);
  return GROUPS.map((x) => ({ key: x.key, plays: acc.get(x.key)!, pct: tot ? (100 * acc.get(x.key)!) / tot : 0 }));
}

/** El grupo nº 1 (sin contar "Resto", que no es un género). */
export function topGroup(mix: Record<string, number>): GenreGroup | null {
  const s = groupShares(mix).filter((x) => x.key !== "resto" && x.plays > 0).sort((a, b) => b.plays - a.plays);
  return s[0]?.key ?? null;
}

/** "Sin reggae ni bandas sonoras" (macrogéneros con menos de 3 escuchas). */
export function heardMacros(mix: Record<string, number>): { n: number; missingText: string } {
  const missing = MACROS.filter((m) => (mix[m.macro] ?? 0) < 3).map((m) => m.short);
  const n = MACROS.length - missing.length;
  if (missing.length === 0) return { n, missingText: "Sonaron todos" };
  if (missing.length === 1) return { n, missingText: `Sin ${missing[0]}` };
  if (missing.length > 4) return { n, missingText: `Faltan ${missing.length}, entre ellos ${missing[0]} y ${missing[1]}` };
  return { n, missingText: `Sin ${missing.slice(0, -1).join(", ")} ni ${missing[missing.length - 1]}` };
}

/** "▲ 6 pts", "▼ 1 pt", "= igual" (puntos de porcentaje, redondeados). */
export function ptsText(cur: number, prev: number): string {
  const d = Math.round(cur) - Math.round(prev);
  if (d === 0) return "= igual";
  const n = Math.abs(d);
  return `${d > 0 ? "▲" : "▼"} ${n} ${n === 1 ? "pt" : "pts"}`;
}

/** Género en auge: el grupo que más puntos sube, entre los que pesan ≥ 5 % (sin "Resto"). */
export function risingGroup(cur: Record<string, number>, prev: Record<string, number>): { key: GenreGroup; pts: number } | null {
  const c = groupShares(cur);
  const p = groupShares(prev);
  if (!p.some((x) => x.plays > 0)) return null;
  const best = c
    .map((x, i) => ({ key: x.key, pct: x.pct, pts: Math.round(x.pct) - Math.round(p[i].pct) }))
    .filter((x) => x.key !== "resto" && x.pct >= 5 && x.pts > 0)
    .sort((a, b) => b.pts - a.pts)[0];
  return best ? { key: best.key, pts: best.pts } : null;
}

/** "3T 2025" */
export function quarterLabel(iso: string): string {
  const [y, m] = iso.split("-").map(Number);
  return `${Math.floor((m - 1) / 3) + 1}T ${y}`;
}

// ---------------------------------------------------------------------
// Frases
// ---------------------------------------------------------------------

/** Titular bajo el título del periodo. */
export function genreHeadline(cur: Record<string, number>, prev: Record<string, number>, sinceYear: number | null): string {
  const top = topGroup(cur);
  if (!top) return "Sin escuchas en este periodo.";
  const c = groupShares(cur);
  const topPct = Math.round(c.find((x) => x.key === top)!.pct);
  if (sinceYear !== null) return `${withArticle(top, true)} manda en tu historial: ${topPct} % de tus escuchas desde ${sinceYear}.`;

  const prevTop = topGroup(prev);
  if (prevTop && prevTop !== top) return `${withArticle(top, true)} le quita ${toArticle(prevTop)} el primer puesto, con el ${topPct} %.`;

  const p = groupShares(prev);
  const move = c
    .map((x, i) => ({ key: x.key, d: Math.round(x.pct) - Math.round(p[i].pct) }))
    .filter((x) => x.key !== top && x.key !== "resto")
    .sort((a, b) => Math.abs(b.d) - Math.abs(a.d))[0];
  const base = `${withArticle(top, true)} sigue mandando, con el ${topPct} %`;
  if (!prevTop || !move || Math.abs(move.d) < 3) return `${base}, sin grandes cambios.`;
  const n = Math.abs(move.d);
  return `${base}; ${withArticle(move.key)} ${move.d > 0 ? "sube" : "baja"} ${n} ${n === 1 ? "punto" : "puntos"}.`;
}

/** % de escuchas de un grupo en cada franja (para la ficha y "Tu día en géneros"). */
export function franjaShares(rows: GenreFranjaRow[]) {
  return FRANJAS.map((f) => {
    const mix: Record<string, number> = {};
    for (const r of rows) if (r.franja === f.n) mix[r.macro] = (mix[r.macro] ?? 0) + r.plays;
    const total = Object.values(mix).reduce((a, b) => a + b, 0);
    return { ...f, total, shares: groupShares(mix) };
  });
}

/** Frase de la ficha de un grupo (como mucho dos datos). */
export function groupInsight(opts: {
  group: GenreGroup;
  curPct: number;
  prevPct: number | null;           // nulo en "siempre"
  isTop: boolean;                   // es el nº 1 del periodo
  prevTop: GenreGroup | null;       // el nº 1 del periodo anterior (nulo si no lo hubo)
  topArtist: { name: string; plays: number } | null;
  groupPlays: number;
  franjas: ReturnType<typeof franjaShares>;
  periodLabel: string;              // "de octubre", "de esta semana"…
}): string {
  const out: string[] = [];
  const { group, curPct, prevPct } = opts;
  if (group === "resto") out.push("Hip hop, R&B, ambient y todo lo que no encaja en los seis grandes.");

  if (prevPct !== null) {
    const d = Math.round(curPct) - Math.round(prevPct);
    const n = Math.abs(d);
    const pts = `${n} ${n === 1 ? "punto" : "puntos"}`;
    if (opts.isTop && opts.prevTop !== group) {
      // Llega al nº 1: a quién se lo quita (o, si antes no había nº 1, que se coloca ahí)
      const what = opts.prevTop ? `le quita el nº 1 ${toArticle(opts.prevTop)}` : "se coloca en el nº 1";
      out.push(d > 0 ? `Sube ${pts} y ${what}.` : `${cap(what)}.`);
    } else if (n >= 2) {
      out.push(`${d > 0 ? "Sube" : "Baja"} ${pts} frente al periodo anterior.`);
    }
  }

  // Un artista que pone él solo buena parte del grupo
  if (opts.topArtist && opts.groupPlays >= 20) {
    const share = Math.round((100 * opts.topArtist.plays) / opts.groupPlays);
    if (share >= 30 && out.length < 2) out.push(`${opts.topArtist.name} pone el ${share} % ${opts.periodLabel}.`);
  }

  // A qué hora suena: si una franja concentra la mitad o más de sus escuchas
  if (out.length < 2 && opts.groupPlays >= 20) {
    const by = opts.franjas.map((f) => ({ f, plays: f.shares.find((s) => s.key === group)!.plays }));
    const best = by.sort((a, b) => b.plays - a.plays)[0];
    const share = Math.round((100 * best.plays) / opts.groupPlays);
    if (share >= 50) out.push(`Suena sobre todo ${best.f.when}: el ${share} % de sus escuchas.`);
  }
  return out.slice(0, 2).join(" ");
}

const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** "por la mañana, por la tarde y por la noche" */
function joinY(items: string[]): string {
  return items.length <= 1 ? (items[0] ?? "") : `${items.slice(0, -1).join(", ")} y ${items[items.length - 1]}`;
}

/** % para las frases: entero desde el 10 %, con un decimal por debajo ("7,1 %", "0,7 %"). */
export function pctText(v: number): string {
  return v >= 10 ? `${Math.round(v)} %` : `${v.toLocaleString("es-ES", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} %`;
}

const MIN_FRANJA = 30;   // escuchas mínimas para hablar de una franja

/** Titular de "Tu día en géneros" (decisiones del 26/10):
 *  1. Quién manda: solo con las franjas de 30 escuchas o más. «A todas horas»
 *     solo si las cuatro llegan a 30 y manda el mismo género en todas; si manda
 *     el mismo pero falta alguna franja, se nombran las franjas y se dice cuántas
 *     escuchas tuvo la que falta. Si mandan géneros distintos, se nombran todas.
 *  2. La franja que destaca (con 30 escuchas o más) para un género que pesa ahí
 *     al menos 1,5 veces más que en el resto del día y es ≥ 5 % de la franja.
 *     «El resto del día» = las otras tres franjas, tengan las escuchas que tengan.
 *     Se dan los dos porcentajes, sin multiplicadores. */
export function dayHeadline(franjas: ReturnType<typeof franjaShares>): string {
  const withData = franjas.filter((f) => f.total >= MIN_FRANJA);
  if (withData.length === 0) return "Pocas escuchas para repartirlas por franjas.";
  const topOf = (f: (typeof franjas)[number]) =>
    f.shares.filter((s) => s.key !== "resto").sort((a, b) => b.plays - a.plays)[0].key;
  const tops = withData.map((f) => ({ f, top: topOf(f) }));

  let first: string;
  if (tops.every((t) => t.top === tops[0].top)) {
    const g = withArticle(tops[0].top, true);
    if (withData.length === franjas.length) {
      first = `${g} manda a todas horas`;
    } else {
      // Las que no llegan: primero las que tuvieron alguna escucha, luego las vacías
      const missing = franjas.filter((f) => f.total < MIN_FRANJA).sort((a, b) => (a.total > 0 ? 0 : 1) - (b.total > 0 ? 0 : 1) || a.n - b.n);
      const notes = missing.map((f, i) =>
        f.total > 0 ? `${f.when} solo hubo ${fmtInt(f.total)} ${f.total === 1 ? "escucha" : "escuchas"}`
          : i === 0 ? `${f.when} no hubo escuchas` : `${f.when} ninguna`,
      );
      first = `${g} manda ${joinY(withData.map((f) => f.when))}; ${joinY(notes)}`;
    }
  } else {
    // Géneros distintos: se agrupan las franjas de cada uno, en orden del día
    const order: GenreGroup[] = [];
    for (const t of tops) if (!order.includes(t.top)) order.push(t.top);
    const parts = order.map((g, i) => {
      const when = joinY(tops.filter((t) => t.top === g).map((t) => t.f.when));
      return i === 0 ? `${cap(when)} manda ${withArticle(g)}` : `${when}, ${withArticle(g)}`;
    });
    first = parts.join("; ");
  }

  let best: { f: (typeof franjas)[number]; key: GenreGroup; pct: number; restPct: number; ratio: number } | null = null;
  for (const f of withData) {
    const rest = franjas.filter((o) => o !== f);
    const restTotal = rest.reduce((a, o) => a + o.total, 0);
    if (!restTotal) continue;
    for (const s of f.shares) {
      if (s.key === "resto" || s.pct < 5) continue;
      const restPlays = rest.reduce((a, o) => a + o.shares.find((x) => x.key === s.key)!.plays, 0);
      if (!restPlays) continue;
      const restPct = (100 * restPlays) / restTotal;
      const ratio = s.pct / restPct;
      if (ratio >= 1.5 && (!best || ratio > best.ratio)) best = { f, key: s.key, pct: s.pct, restPct, ratio };
    }
  }
  if (!best) return `${first}.`;
  return `${first}. ${cap(best.f.when)}, ${withArticle(best.key)} es el ${pctText(best.pct)} de lo que suena, frente al ${pctText(best.restPct)} en el resto del día.`;
}

/** Movimiento de un microgénero frente al periodo anterior (símbolo + texto). */
export function microMove(rank: number, prevRank: number | null): { symbol: string; title: string } {
  if (prevRank === null || prevRank > 50) return { symbol: "NUEVO", title: "Nuevo entre tus microgéneros" };
  if (prevRank === rank) return { symbol: "=", title: "Igual que en el periodo anterior" };
  return prevRank > rank
    ? { symbol: "▲", title: `Sube (era el nº ${prevRank})` }
    : { symbol: "▼", title: `Baja (era el nº ${prevRank})` };
}

/** "más variado que el 72 % de tus meses" */
export function varietyBeatsText(beats: number | null, grain: "week" | "month" | "year"): string | null {
  if (beats === null) return null;
  const unit = grain === "week" ? "semanas" : grain === "year" ? "años" : "meses";
  return `más variado que el ${fmtInt(beats)} % de tus ${unit}`;
}

/** "Géneros de octubre", "Géneros de la semana pasada"; sin periodo, "Tus géneros de siempre". */
export function genreTitle(periodTitle: string | null): string {
  if (periodTitle === null) return "Tus géneros de siempre";
  const t = periodTitle.charAt(0).toLowerCase() + periodTitle.slice(1);
  return t.startsWith("semana") ? `Géneros de la ${t}` : `Géneros de ${t}`;
}
