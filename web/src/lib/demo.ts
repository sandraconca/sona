// Datos de la demo: respuestas de las funciones api_* guardadas por
// `python -m sona_ingest.demo snapshot` en web/demo-data, un fichero .json.gz
// por función (y por periodo en las más grandes). Se leen la primera vez que
// hacen falta y se quedan en memoria.
import "server-only";

import { readFile } from "node:fs/promises";
import path from "node:path";
import { gunzipSync } from "node:zlib";

import { periodStart } from "@/lib/period";
import type { NowPlaying } from "@/lib/now-playing";
import type { PeriodKey } from "@/lib/types";

const DIR = path.join(process.cwd(), "demo-data");
const files = new Map<string, Promise<Record<string, unknown>>>();

type Args = Record<string, unknown>;

/**
 * Clave de una respuesta: igual que key() en ingest/sona_ingest/demo.py.
 *  * El ancla de los periodos se normaliza a su primer día (el resultado solo
 *    depende del periodo).
 *  * Los tops se guardan con 50 puestos: el límite y el desplazamiento se
 *    aplican después (ver demoRpc).
 */
export function demoKey(fn: string, args: Args): string {
  const a: Args = { ...args };
  if (fn === "api_top") {
    delete a.p_limit;
    delete a.p_offset;
  }
  const period = a.p_period as string | undefined;
  if (period && period !== "all" && typeof a.p_anchor === "string") {
    a.p_anchor = periodStart(period as PeriodKey, a.p_anchor);
  }
  const sorted = Object.fromEntries(Object.entries(a).sort(([x], [y]) => (x < y ? -1 : x > y ? 1 : 0)));
  return JSON.stringify(sorted);
}

/** Fichero en el que está cada función (las grandes, partidas por periodo). */
export function demoFile(fn: string, args: Args): string {
  const period = args.p_period as string | undefined;
  const split = ["api_kpis", "api_series", "api_top", "api_top_insights", "api_discovery_kpis", "api_returned_artists",
    "api_discoveries", "api_genre_overview", "api_microgenres", "api_genre_franjas"];
  if (!split.includes(fn) || !period) return fn;
  // Los tops por día, los más pesados, van además en un fichero por año
  if (fn === "api_top" && period === "day" && typeof args.p_anchor === "string") return `${fn}.day.${args.p_anchor.slice(0, 4)}`;
  return `${fn}.${period}`;
}

function load(file: string): Promise<Record<string, unknown>> {
  let p = files.get(file);
  if (!p) {
    p = readFile(path.join(DIR, `${file}.json.gz`)).then((buf) => JSON.parse(gunzipSync(buf).toString("utf8")));
    p.catch(() => files.delete(file)); // si falla, se reintenta en la siguiente petición
    files.set(file, p);
  }
  return p;
}

/** Igual que rpc() de data.ts, pero desde la foto. */
export async function demoRpc<T>(fn: string, args: Args = {}): Promise<T> {
  // Lo que en producción depende del momento o de Spotify, fijo
  if (fn === "api_updated_at") {
    const m = await demoMeta();
    return { analytics_refreshed_at: m.last_scrobble_at, last_scrobble_at: m.last_scrobble_at, today: m.today, source_alert: null } as T;
  }
  if (fn === "api_spotify_auth_status") {
    return { authorized_at: null, expires_at: null, can_create_playlists: true, can_modify_public: true, auth_error: null } as T;
  }
  const file = demoFile(fn, args);
  const k = demoKey(fn, args);
  const data = await load(file).catch(() => ({}) as Record<string, unknown>);
  if (!(k in data)) {
    console.warn(`[demo] sin datos: ${file} ${k}`);
    throw new Error("No disponible en la demo.");
  }
  const res = data[k];
  if (fn === "api_top" && Array.isArray(res)) {
    const offset = Number(args.p_offset ?? 0);
    return res.slice(offset, offset + Number(args.p_limit ?? 10)) as T;
  }
  return res as T;
}

type Meta = { today: string; first_day: string; last_scrobble_at: string | null; now_playing: NowPlaying | null };
let meta: Promise<Meta> | undefined;

export function demoMeta(): Promise<Meta> {
  meta ??= readFile(path.join(DIR, "meta.json"), "utf8").then((s) => JSON.parse(s) as Meta);
  return meta;
}
