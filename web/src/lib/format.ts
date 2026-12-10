// Formatos en español (números, variaciones, tiempo relativo, movimientos).
// Funciones puras, probadas en format.test.ts.

import type { Movement } from "@/lib/types";
import { DEMO, DEMO_NOW } from "@/lib/demo-config";

// "always": agrupa también los números de 4 cifras (1.904), como en el mockup;
// por defecto, en español, 1904 no lleva punto.
const intFmt = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 0, useGrouping: "always" } as Intl.NumberFormatOptions);
const dec1Fmt = new Intl.NumberFormat("es-ES", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

export function fmtInt(n: number | null | undefined): string {
  return intFmt.format(Math.round(n ?? 0));
}

export function fmtDec1(n: number): string {
  return dec1Fmt.format(n);
}

export type Delta = { text: string; dir: "up" | "down" | "same" | "none"; sr: string };

/** Variación en %: "▲ 12 %", "▼ 4 %", "= igual". */
export function deltaPct(cur: number, prev: number): Delta {
  if (prev === 0 && cur === 0) return { text: "= igual", dir: "same", sr: "Igual que el periodo anterior" };
  if (prev === 0) return { text: "▲ nuevo", dir: "up", sr: "Sin datos en el periodo anterior" };
  const pct = Math.round(((cur - prev) / prev) * 100);
  if (pct === 0) return { text: "= igual", dir: "same", sr: "Igual que el periodo anterior" };
  return pct > 0
    ? { text: `▲ ${fmtInt(pct)} %`, dir: "up", sr: `Sube un ${pct} %` }
    : { text: `▼ ${fmtInt(-pct)} %`, dir: "down", sr: `Baja un ${-pct} %` };
}

/** Variación absoluta: "▲ 3", "▼ 4", "= igual". */
export function deltaAbs(cur: number, prev: number): Delta {
  const d = cur - prev;
  if (d === 0) return { text: "= igual", dir: "same", sr: "Igual que el periodo anterior" };
  return d > 0
    ? { text: `▲ ${fmtInt(d)}`, dir: "up", sr: `${d} más que el periodo anterior` }
    : { text: `▼ ${fmtInt(-d)}`, dir: "down", sr: `${-d} menos que el periodo anterior` };
}

/** "hace 12 min", "hace 3 h", "hace 2 días". */
// En la demo, «ahora» es el momento de la foto de los datos
export function relativeTime(iso: string | null, now: Date = DEMO ? new Date(DEMO_NOW) : new Date()): string {
  if (!iso) return "sin datos";
  const mins = Math.max(0, Math.round((now.getTime() - new Date(iso).getTime()) / 60000));
  if (mins < 1) return "hace un momento";
  if (mins < 60) return `hace ${mins} min`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `hace ${hours} h`;
  const days = Math.round(hours / 24);
  return days === 1 ? "hace 1 día" : `hace ${days} días`;
}

/** Movimiento en un top: símbolo + texto (nunca solo color). */
export function movementLabel(movement: Movement, n: number | null): { text: string; title: string } {
  switch (movement) {
    case "new":
      return { text: "NUEVO", title: "Nuevo en el top" };
    case "up":
      return { text: `▲ ${n}`, title: `Sube ${n} ${n === 1 ? "puesto" : "puestos"}` };
    case "down":
      return { text: `▼ ${n}`, title: `Baja ${n} ${n === 1 ? "puesto" : "puestos"}` };
    default:
      return { text: "=", title: "Mantiene la posición" };
  }
}
