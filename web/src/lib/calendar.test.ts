import { describe, expect, it } from "vitest";

import { bestRun, calendarRange } from "./calendar";

const day = (date: string, plays: number) => ({ date, dow: 0, plays, minutes: 0 });

describe("calendario anual", () => {
  it("año cerrado: semanas completas del 1/1 al 31/12", () => {
    // 2025: 1/1 es miércoles y 31/12 también
    expect(calendarRange("2026-12-10", 2025)).toEqual({
      from: "2024-12-30", to: "2026-01-04", first: "2025-01-01", last: "2025-12-31",
    });
  });

  it("sin año: las 53 semanas que terminan hoy", () => {
    expect(calendarRange("2026-12-10", null)).toEqual({ from: "2025-12-08", to: "2026-12-10", first: null, last: "2026-12-10" });
  });

  it("mejor racha: la más larga y, si empatan, la primera", () => {
    const days = [day("2025-01-01", 1), day("2025-01-02", 3), day("2025-01-03", 0),
      day("2025-01-04", 2), day("2025-01-05", 1), day("2025-01-06", 0)];
    expect(bestRun(days)).toEqual({ len: 2, from: "2025-01-01", to: "2025-01-02" });
    expect(bestRun([day("2025-01-01", 0)])).toEqual({ len: 0, from: null, to: null });
    // Un hueco en la lista corta la racha aunque no haya día con 0
    expect(bestRun([day("2025-01-01", 1), day("2025-01-03", 1)]).len).toBe(1);
  });
});
