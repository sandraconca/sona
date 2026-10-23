import { describe, expect, it } from "vitest";

import {
  comparisonLabel, prevPeriodLabel, isIsoDate, madridToday, parsePeriodParams, peakSentence, periodEnd, periodStart,
  periodTitle, rangeLabel, rangeLabelShort, shiftPeriod,
} from "./period";

const TODAY = "2026-10-22"; // jueves

describe("hoy en Madrid", () => {
  it("usa la hora de Madrid, no la del servidor", () => {
    // 23:30 UTC del 21 de octubre = 01:30 del 22 en Madrid (verano)
    expect(madridToday(new Date("2026-10-21T23:30:00Z"))).toBe("2026-10-22");
    // tras el cambio de hora (invierno, UTC+1)
    expect(madridToday(new Date("2026-12-31T23:30:00Z"))).toBe("2027-01-01");
  });
});

describe("límites de periodo", () => {
  it("la semana va de lunes a domingo", () => {
    expect(periodStart("week", TODAY)).toBe("2026-10-19");
    expect(periodEnd("week", TODAY)).toBe("2026-10-25");
    expect(periodStart("week", "2026-10-25")).toBe("2026-10-19"); // domingo
  });
  it("meses y años", () => {
    expect(periodEnd("month", "2028-02-10")).toBe("2028-02-29");
    expect(periodStart("year", TODAY)).toBe("2026-01-01");
  });
  it("anterior y siguiente; nunca hacia el futuro", () => {
    expect(shiftPeriod("week", TODAY, -1, TODAY)).toBe("2026-10-12");
    expect(shiftPeriod("week", TODAY, 1, TODAY)).toBeNull();
    expect(shiftPeriod("month", "2026-03-31", -1, TODAY)).toBe("2026-02-01");
    expect(shiftPeriod("day", "2026-10-21", 1, TODAY)).toBe("2026-10-22");
  });
});

describe("parámetros de la URL", () => {
  it("valores por defecto y fechas no válidas", () => {
    expect(parsePeriodParams(undefined, undefined, TODAY)).toEqual({ period: "week", anchor: TODAY });
    expect(parsePeriodParams("mes", "2026-02-30", TODAY)).toEqual({ period: "month", anchor: TODAY });
    expect(parsePeriodParams("ano", "2030-01-01", TODAY)).toEqual({ period: "year", anchor: TODAY });
    expect(parsePeriodParams("dia", "2026-10-01", TODAY)).toEqual({ period: "day", anchor: "2026-10-01" });
    expect(isIsoDate("2026-13-01")).toBe(false);
  });
});

describe("textos", () => {
  it("títulos", () => {
    expect(periodTitle("week", TODAY, TODAY)).toBe("Esta semana");
    expect(periodTitle("week", "2026-10-14", TODAY)).toBe("Semana pasada");
    expect(periodTitle("week", "2026-10-07", TODAY)).toBe("Semana del 5 oct");
    expect(periodTitle("day", "2026-10-21", TODAY)).toBe("Ayer");
    expect(periodTitle("month", TODAY, TODAY)).toBe("Octubre");
    expect(periodTitle("month", "2025-10-01", TODAY)).toBe("Octubre 2025");
  });
  it("rangos", () => {
    expect(rangeLabel("week", TODAY, TODAY)).toBe("19 – 25 de octubre de 2026");
    expect(rangeLabel("week", "2025-10-01", TODAY)).toBe("29 de septiembre – 5 de octubre de 2025");
    expect(rangeLabel("month", TODAY, TODAY)).toBe("1 – 22 de octubre de 2026");
    expect(rangeLabel("year", TODAY, TODAY)).toBe("1 de enero – 22 de octubre");
    expect(rangeLabel("day", "2026-10-20", TODAY)).toBe("Martes, 20 de octubre");
    expect(rangeLabelShort("week", TODAY, TODAY)).toBe("19 – 25 oct 2026");
  });
  it("comparativas y frase del pico", () => {
    expect(comparisonLabel("month", TODAY, TODAY)).toBe("vs. septiembre a esta fecha");
    expect(comparisonLabel("year", "2025-05-01", TODAY)).toBe("vs. 2024");
    expect(prevPeriodLabel("month", TODAY, TODAY)).toBe("en septiembre a estas alturas");
    expect(prevPeriodLabel("week", "2026-10-01", TODAY)).toBe("la semana anterior");
    expect(peakSentence("week", "2026-10-23T00:00:00", 1200, true)).toBe("El viernes fue tu día más musical: 1.200 escuchas.");
  });
});
