import { describe, expect, it } from "vitest";

import { leaderInsight, newInsight, parseTopsParams, sparkValues } from "./tops";

describe("parseTopsParams", () => {
  it("valores por defecto y valores raros", () => {
    expect(parseTopsParams()).toEqual({ entity: "artist", view: "lista", limit: 10 });
    expect(parseTopsParams("canciones", "mosaico", "50")).toEqual({ entity: "track", view: "mosaico", limit: 50 });
    expect(parseTopsParams("x", "y", "999")).toEqual({ entity: "artist", view: "lista", limit: 10 });
  });
});

describe("textos de los datos destacados", () => {
  it("racha del nº 1 con el género del periodo", () => {
    expect(leaderInsight("week", "Nora Kai", 3).rest).toBe("lleva 3 semanas seguidas en el nº 1");
    expect(leaderInsight("month", "Nora Kai", 2).rest).toBe("lleva 2 meses seguidos en el nº 1");
    expect(leaderInsight("day", "Nora Kai", 1).rest).toBe("es tu nº 1 de hoy");
  });

  it("novedades en singular, plural y femenino", () => {
    expect(newInsight("track", 1).strong).toBe("1 canción nueva");
    expect(newInsight("album", 3).strong).toBe("3 álbumes nuevos");
    expect(newInsight("artist", 0).strong).toBe("Ninguna novedad");
  });
});

describe("sparkValues", () => {
  it("en el año agrupa por meses", () => {
    const daily = [
      { fecha: "2026-01-05", escuchas: 2 },
      { fecha: "2026-01-20", escuchas: 3 },
      { fecha: "2026-03-01", escuchas: 4 },
    ];
    const v = sparkValues("year", daily);
    expect(v).toHaveLength(12);
    expect(v.slice(0, 3)).toEqual([5, 0, 4]);
    expect(sparkValues("week", daily)).toEqual([2, 3, 4]);
  });
});
