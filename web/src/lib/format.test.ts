import { describe, expect, it } from "vitest";

import { deltaAbs, deltaPct, fmtDec1, fmtInt, movementLabel, relativeTime } from "./format";

describe("formatos", () => {
  it("números en español, agrupando también las 4 cifras", () => {
    expect(fmtInt(1904)).toBe("1.904");
    expect(fmtInt(110017)).toBe("110.017");
    expect(fmtDec1(6.42)).toBe("6,4");
  });
  it("variaciones con símbolo", () => {
    expect(deltaPct(642, 573).text).toBe("▲ 12 %");
    expect(deltaPct(83, 87).text).toBe("▼ 5 %");
    expect(deltaPct(5, 0).text).toBe("▲ nuevo");
    expect(deltaPct(0, 0).text).toBe("= igual");
    expect(deltaAbs(9, 6).text).toBe("▲ 3");
  });
  it("tiempo relativo", () => {
    const now = new Date("2026-10-23T12:00:00Z");
    expect(relativeTime("2026-10-23T11:48:00Z", now)).toBe("hace 12 min");
    expect(relativeTime("2026-10-23T09:00:00Z", now)).toBe("hace 3 h");
    expect(relativeTime(null, now)).toBe("sin datos");
  });
  it("movimientos en los tops", () => {
    expect(movementLabel("up", 2)).toEqual({ text: "▲ 2", title: "Sube 2 puestos" });
    expect(movementLabel("new", null).text).toBe("NUEVO");
    expect(movementLabel("same", 0).text).toBe("=");
  });
});
