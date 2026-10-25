import { describe, expect, it } from "vitest";

import { groupOf, sumByGroup } from "./genres";

describe("grupos de macrogéneros", () => {
  it("los seis grandes tienen su grupo y el resto va a 'resto'", () => {
    expect(groupOf("Pop")).toBe("pop");
    expect(groupOf("Electrónica y baile")).toBe("electronica");
    expect(groupOf("Hip hop y rap")).toBe("resto");
    expect(groupOf("Sin género")).toBe("resto");
    expect(groupOf(null)).toBe("resto");
  });

  it("suma por grupo en el orden fijo de la paleta", () => {
    const r = sumByGroup([
      { macro: "Pop", value: 10 },
      { macro: "Hip hop y rap", value: 3 },
      { macro: "R&B, soul y jazz", value: 2 },
    ]);
    expect(r[0]).toEqual({ key: "indie", value: 0 });
    expect(r.find((x) => x.key === "pop")!.value).toBe(10);
    expect(r.find((x) => x.key === "resto")!.value).toBe(5);
  });
});
