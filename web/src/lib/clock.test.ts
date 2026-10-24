import { describe, expect, it } from "vitest";

import { heatInsight, heatLevel, heatThresholds, hourlySeries, parseFilter, peakIndex } from "./clock";
import type { ClockCell } from "./types";

const cell = (dow: number, hour: number, plays: number, days = 10): ClockCell =>
  ({ dow, hour, plays, days, avg_plays: plays / days });

describe("filtro", () => {
  it("valores por defecto", () => {
    expect(parseFilter()).toBe("todos");
    expect(parseFilter("finde")).toBe("finde");
    expect(parseFilter("x")).toBe("todos");
  });
});

describe("hourlySeries", () => {
  // lunes (13 días) y sábado (12 días), a las 18 h
  const cells = [cell(1, 18, 26, 13), cell(6, 18, 60, 12)];

  it("media por día de los días del filtro", () => {
    expect(hourlySeries(cells, "laborables")[18]).toBeCloseTo(2);
    expect(hourlySeries(cells, "finde")[18]).toBeCloseTo(5);
    expect(hourlySeries(cells, "todos")[18]).toBeCloseTo(86 / 25);
    expect(hourlySeries(cells, "todos")[3]).toBe(0);
  });

  it("hora punta", () => {
    expect(peakIndex(hourlySeries(cells, "todos"))).toBe(18);
  });
});

describe("mapa de calor", () => {
  it("niveles por cuartiles y 0 sin escuchas", () => {
    const cells = [1, 2, 3, 4, 5, 6, 7, 8].map((p, i) => cell(1, i, p, 1));
    const t = heatThresholds(cells);
    expect(heatLevel(0, t)).toBe(0);
    expect(heatLevel(1, t)).toBe(1);
    expect(heatLevel(8, t)).toBe(4);
  });

  it("frase con la franja y el día más intensos", () => {
    const cells = [cell(5, 19, 40), cell(6, 1, 30), cell(2, 9, 10)];
    expect(heatInsight(cells, "todos")).toBe("La tarde del viernes es tu momento más intenso de la semana.");
    expect(heatInsight(cells, "finde")).toBe("La madrugada del sábado es tu momento más intenso del fin de semana.");
    expect(heatInsight([], "todos")).toBe("Todavía no hay escuchas en estos días.");
  });
});
