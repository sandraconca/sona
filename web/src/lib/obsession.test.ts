import { describe, expect, it } from "vitest";

import { dateRange, obsessionLine, parseObsessionParams, shortDay, shortMonth, trendLabel, typicalMetrics, versusTypical } from "./obsession";
import type { ObsessionDetail } from "./types";

const base = {
  entity: "track", key: "1", name: "Sal", artist_name: "Marea Baja", album_name: "Costa", macro: null,
  image: null, image_md: null, image_sm: null, plays_7d: 9, weekly_avg: 1, ratio: 4, share_pct: 10,
  first_day: "2026-10-01", day_n: 25, trend: "same", franja: "mañana", franja_pct: 64, extra: {},
  daily: [], typical: null,
} as ObsessionDetail;

describe("parámetros", () => {
  it("valores por defecto", () => {
    expect(parseObsessionParams()).toEqual({ kind: "track", by: "month" });
    expect(parseObsessionParams("artista", "semana")).toEqual({ kind: "artist", by: "week" });
  });
});

describe("textos", () => {
  it("fechas cortas", () => {
    expect(shortDay("2026-10-02")).toBe("2 oct");
    expect(shortMonth("2025-11-01", 2026)).toBe("nov 2025");
    expect(shortMonth("2026-10-01", 2026)).toBe("oct");
    expect(dateRange("2026-10-19", "2026-10-25")).toBe("19 – 25 de octubre de 2026");
    expect(dateRange("2026-09-28", "2026-10-04")).toBe("28 de septiembre – 4 de octubre de 2026");
  });

  it("estado con símbolo y texto", () => {
    expect(trendLabel({ trend: "up", day_n: 23 })).toBe("▲ Sigue subiendo · día 23");
    expect(trendLabel({ trend: "same", day_n: 3 })).toBe("= Se mantiene alta · día 3");
  });

  it("frase según el tipo", () => {
    // 15/10/2026 es jueves
    const t = { ...base, extra: { max_streak: 9, max_streak_date: "2026-10-15" } };
    expect(obsessionLine(t)).toBe("El jueves la pusiste 9 veces seguidas. El 64 % de sus escuchas del último mes son por la mañana.");
    const a = { ...base, entity: "artist" as const, name: "Nora Kai", franja: null, extra: { days_in_a_row: 9 } };
    expect(obsessionLine(a)).toBe("Llevas 9 días seguidos escuchando a Nora Kai.");
    const al = { ...base, entity: "album" as const, franja: null, extra: { tracks_heard: 10, total_tracks: 11 } };
    expect(obsessionLine(al)).toBe("Has escuchado 10 de sus 11 canciones.");
    expect(obsessionLine({ ...al, extra: { tracks_heard: 12, total_tracks: 12 } })).toBe("Has escuchado el álbum entero.");
  });
});

describe("obsesión típica", () => {
  const curve = [0.2, 0.5, 1, 0.8, 0.45, 0.3, 0.2, 0.1];

  it("pico, mitad y final", () => {
    expect(typicalMetrics(curve)).toEqual({ peakDay: 2, halfAfterPeak: 2, lasts: 6 });
  });

  it("comparación con la típica el mismo día", () => {
    // Empieza en la posición 1 y sigue alta: por encima de la típica
    expect(versusTypical([0, 1, 2, 3, 3, 3, 3], 1, curve)).toBe("above");
    expect(versusTypical([0, 0], -1, curve)).toBeNull();
  });
});
