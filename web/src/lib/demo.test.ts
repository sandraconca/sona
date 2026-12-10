import { describe, expect, it, vi } from "vitest";

vi.mock("server-only", () => ({}));
const { demoFile, demoKey } = await import("./demo");

// Las mismas claves comprueba ingest/tests/test_demo.py con key() de Python
describe("claves de la demo", () => {
  it("normaliza el ancla al inicio del periodo y quita límite y desplazamiento de los tops", () => {
    const k = demoKey("api_top", { p_entity: "track", p_period: "year", p_anchor: "2025-12-31", p_limit: 5, p_offset: 0 });
    expect(k).toBe('{"p_anchor":"2025-01-01","p_entity":"track","p_period":"year"}');
    expect(demoKey("api_kpis", { p_period: "week", p_anchor: "2025-12-31" })).toBe('{"p_anchor":"2025-12-29","p_period":"week"}');
  });

  it("sin periodo, el ancla va tal cual; «siempre» tampoco se normaliza", () => {
    expect(demoKey("api_hidden_gems", { p_anchor: "2025-12-31" })).toBe('{"p_anchor":"2025-12-31"}');
    expect(demoKey("api_genre_overview", { p_period: "all", p_anchor: "2025-12-31" })).toBe('{"p_anchor":"2025-12-31","p_period":"all"}');
    expect(demoKey("api_discovery_cohort", { p_year: 2024 })).toBe('{"p_year":2024}');
  });

  it("las funciones grandes van en un fichero por periodo", () => {
    expect(demoFile("api_top", { p_period: "day", p_anchor: "2024-03-05" })).toBe("api_top.day.2024");
    expect(demoFile("api_top", { p_period: "week", p_anchor: "2024-03-04" })).toBe("api_top.week");
    expect(demoFile("api_period_song", { p_period: "year" })).toBe("api_period_song");
    expect(demoFile("api_streaks", {})).toBe("api_streaks");
  });
});
