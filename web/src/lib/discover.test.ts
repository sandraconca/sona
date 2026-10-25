import { describe, expect, it } from "vitest";

import { discoverPeriodSlug, discoverTitle, gapText, hookOf, mainstreamLabel, parseSort, shareText, spotifyArtistUrl } from "./discover";

describe("parámetros", () => {
  it("periodo (sin día) y orden", () => {
    expect(discoverPeriodSlug()).toBe("mes");
    expect(discoverPeriodSlug("dia")).toBe("mes");
    expect(discoverPeriodSlug("ano")).toBe("ano");
    expect(parseSort("recientes")).toBe("recent");
    expect(parseSort()).toBe("plays");
    expect(discoverTitle("Octubre")).toBe("Descubrimientos de octubre");
    expect(discoverTitle("Esta semana")).toBe("Descubrimientos de esta semana");
    expect(discoverTitle("Semana pasada")).toBe("Descubrimientos de la semana pasada");
    expect(discoverTitle("2026")).toBe("Descubrimientos de 2026");
  });
});

describe("textos", () => {
  it("índice mainstream en palabras", () => {
    expect(mainstreamLabel(10)).toBe("Muy de nicho");
    expect(mainstreamLabel(50)).toBe("Equilibrado");
    expect(mainstreamLabel(77)).toBe("Bastante mainstream");
    expect(mainstreamLabel(80)).toBe("Muy mainstream");
  });

  it("enganche con símbolo y texto", () => {
    expect(hookOf(6).text).toBe("● Enganche");
    expect(hookOf(2).text).toBe("◐ En prueba");
    expect(hookOf(1).text).toBe("○ Una sola vez");
  });

  it("tu parte de sus escuchas", () => {
    expect(shareText(6, 100)).toBe("Tú eres el 6 % de sus escuchas");
    expect(shareText(37, 232628)).toBe("1 de cada 6.300 escuchas suyas son tuyas");
    expect(shareText(5, null)).toBeNull();
  });

  it("tiempo sin sonar y enlace", () => {
    expect(gapText(425)).toBe("14 meses");
    expect(gapText(995)).toBe("3 años");
    expect(spotifyArtistUrl("A B", null)).toBe("https://open.spotify.com/search/A%20B");
    expect(spotifyArtistUrl("A", "x1")).toBe("https://open.spotify.com/artist/x1");
  });
});
