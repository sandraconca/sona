// Pantalla Tops: parámetros de la URL y textos. Funciones puras (sin React
// ni red), probadas en tops.test.ts.
//
// URL: /tops?p=semana&d=2026-10-22&e=canciones&v=mosaico&n=50
//   e = artistas | albumes | canciones   (por defecto, artistas)
//   v = lista | mosaico                   (por defecto, lista)
//   n = 10 | 50                           (cuántos puestos; por defecto, 10)

import type { PeriodKey, TopEntity } from "@/lib/types";

export const ENTITIES: { key: TopEntity; slug: string; label: string }[] = [
  { key: "artist", slug: "artistas", label: "Artistas" },
  { key: "album", slug: "albumes", label: "Álbumes" },
  { key: "track", slug: "canciones", label: "Canciones" },
];

export type TopsView = "lista" | "mosaico";

export function parseTopsParams(e?: string, v?: string, n?: string) {
  const entity = ENTITIES.find((x) => x.slug === e)?.key ?? "artist";
  const view: TopsView = v === "mosaico" ? "mosaico" : "lista";
  const limit = n === "50" ? 50 : 10;
  return { entity, view, limit };
}

export function entitySlug(entity: TopEntity): string {
  return ENTITIES.find((x) => x.key === entity)!.slug;
}

// Nombres en singular y plural, con su género (para "nuevos" / "nuevas")
const NOUN: Record<TopEntity, { one: string; many: string; fem: boolean }> = {
  artist: { one: "artista", many: "artistas", fem: false },
  album: { one: "álbum", many: "álbumes", fem: false },
  track: { one: "canción", many: "canciones", fem: true },
};

const UNIT: Record<PeriodKey, { one: string; many: string; fem: boolean; this: string }> = {
  day: { one: "día", many: "días", fem: false, this: "de hoy" },
  week: { one: "semana", many: "semanas", fem: true, this: "de la semana" },
  month: { one: "mes", many: "meses", fem: false, this: "del mes" },
  year: { one: "año", many: "años", fem: false, this: "del año" },
};

/** "Sophia Stel lleva 3 semanas seguidas en el nº 1" / "… es tu nº 1 de la semana". */
export function leaderInsight(period: PeriodKey, name: string, streak: number): { strong: string; rest: string } {
  const u = UNIT[period];
  if (streak >= 2) {
    return { strong: name, rest: `lleva ${streak} ${u.many} ${u.fem ? "seguidas" : "seguidos"} en el nº 1` };
  }
  return { strong: name, rest: `es tu nº 1 ${u.this}` };
}

/** "2 artistas nuevos en tu top 10", "1 canción nueva…", "Ninguna novedad…". */
export function newInsight(entity: TopEntity, n: number): { strong: string; rest: string } {
  const w = NOUN[entity];
  if (n === 0) return { strong: "Ninguna novedad", rest: "en tu top 10" };
  const adj = n === 1 ? (w.fem ? "nueva" : "nuevo") : w.fem ? "nuevas" : "nuevos";
  return { strong: `${n} ${n === 1 ? w.one : w.many} ${adj}`, rest: "en tu top 10" };
}

/** Escuchas por casilla para la minigráfica del nº 1. En el año, por meses
 *  (365 barras no se leen); en el resto, tal cual (días u horas). */
export function sparkValues(period: PeriodKey, daily: { fecha?: string; escuchas: number }[]): number[] {
  if (period !== "year") return daily.map((d) => d.escuchas);
  const months = new Array(12).fill(0);
  for (const d of daily) if (d.fecha) months[Number(d.fecha.slice(5, 7)) - 1] += d.escuchas;
  return months;
}
