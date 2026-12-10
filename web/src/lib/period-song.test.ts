import { describe, expect, it } from "vitest";

import { periodSongBar, periodSongEyebrow, periodSongSentence } from "./period-song";
import type { PeriodSong } from "./types";

const months = (counts: number[]) =>
  counts.map((escuchas, i) => {
    const m = String(i + 1).padStart(2, "0");
    return { desde: `2025-${m}-01`, hasta: `2025-${m}-28`, escuchas };
  });

describe("canción del mes / del año", () => {
  it("título con «hasta hoy» si el periodo sigue en curso", () => {
    expect(periodSongEyebrow({ period: "year", is_current: false })).toBe("Canción del año");
    expect(periodSongEyebrow({ period: "month", is_current: true })).toBe("Canción del mes · hasta hoy");
  });

  it("año: meses en que sonó y su mejor mes", () => {
    const s = { period: "year" as const, days: 34, days_total: 365, buckets: months([0, 0, 0, 14, 19, 7, 3, 2, 1, 3, 2, 2]) };
    expect(periodSongSentence(s)).toBe("Sonó en 9 de los 12 meses. Su mejor mes fue mayo, con 19 escuchas.");
    expect(periodSongBar("year", s.buckets[4])).toEqual({ short: "M", long: "Mayo: 19 escuchas" });
  });

  it("mes: días y mejor semana, con semanas recortadas al mes", () => {
    const buckets: PeriodSong["buckets"] = [
      { desde: "2025-03-01", hasta: "2025-03-02", escuchas: 0 },
      { desde: "2025-03-03", hasta: "2025-03-09", escuchas: 6 },
      { desde: "2025-03-10", hasta: "2025-03-16", escuchas: 10 },
      { desde: "2025-03-31", hasta: "2025-03-31", escuchas: 1 },
    ];
    const s = { period: "month" as const, days: 13, days_total: 31, buckets };
    expect(periodSongSentence(s)).toBe("La escuchaste 13 días de 31. Su mejor semana fue del 10 al 16, con 10 escuchas.");
    expect(periodSongBar("month", buckets[0])).toEqual({ short: "1–2", long: "Del 1 al 2 de marzo: 0 escuchas" });
    expect(periodSongBar("month", buckets[3]).short).toBe("31");
  });

  it("singulares y un solo tramo", () => {
    const s = { period: "month" as const, days: 1, days_total: 1, buckets: [{ desde: "2026-12-01", hasta: "2026-12-01", escuchas: 1 }] };
    expect(periodSongSentence(s)).toBe("La escuchaste 1 día de 1.");
    expect(periodSongSentence({ ...s, period: "year" as const })).toBe("Su mejor mes fue diciembre, con 1 escucha.");
  });
});
