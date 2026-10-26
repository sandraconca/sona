import { describe, expect, it } from "vitest";

import type { YearSummary } from "./types";
import {
  ageBars, ageLine, agoText, eraDuration, eraMonths, joinNames, longDate, onThisDayIntro, parseViajeParams, sinceText, survivorsText, yearLine,
} from "./viaje";

const TODAY = "2026-10-26";

/** Un año de ejemplo: solo lo que usa la frase. */
function yr(year: number, o: {
  plays: number; artists?: number; disc?: number | null; top: [number, string, number];
  mix?: Partial<YearSummary["mix"]>; songDay?: number; first?: string; alive?: number;
}): YearSummary {
  return {
    year, plays: o.plays, artists: o.artists ?? 1000, discoveries: o.disc === undefined ? 300 : o.disc,
    first_day: o.first ?? `${year}-01-01`, last_day: `${year}-12-31`,
    top_artist: { artist_key: o.top[0], name: o.top[1], plays: o.top[2], image: null, has_photo: true },
    top_track: { track_key: 1, name: "Canción", artist_name: o.top[1], album_name: null, cover: null, plays: 50 },
    top_album: null,
    mix: o.mix ?? { indie: 30, pop: 30, resto: 40 },
    best_day: { date: `${year}-03-01`, plays: 100 },
    song_day: { date: `${year}-03-21`, plays: o.songDay ?? 5, name: "Bucle", artist_name: "X" },
    top20: 20, top20_alive: o.alive ?? 10,
  };
}

// Historia inventada: 2017 parcial, 2019 récord de escuchas, 2020 domina
// Taylor como nunca, 2021 repite, 2022 récord de descubrimientos, 2023 año pop,
// 2024 el más tranquilo, 2025 vuelve Lorde, 2026 en curso.
const ALL = [
  yr(2017, { plays: 4000, disc: null, top: [1, "Lorde", 160], first: "2017-07-17" }),
  yr(2018, { plays: 12000, top: [1, "Lorde", 300], songDay: 12 }),
  yr(2019, { plays: 17000, top: [2, "Taylor Swift", 600] }),
  yr(2020, { plays: 12500, top: [2, "Taylor Swift", 1600] }),
  yr(2021, { plays: 12500, top: [2, "Taylor Swift", 800], songDay: 4 }),
  yr(2022, { plays: 12800, disc: 1400, top: [3, "Charli xcx", 500] }),
  yr(2023, { plays: 12000, top: [3, "Charli xcx", 600], mix: { pop: 60, indie: 10, resto: 30 } }),
  yr(2024, { plays: 9000, top: [4, "Fred again..", 400] }),
  yr(2025, { plays: 9500, top: [1, "Lorde", 500] }),
  yr(2026, { plays: 6000, top: [3, "Charli xcx", 200] }),
];
const line = (y: number) => yearLine(y, ALL, TODAY);

describe("la frase de cada año", () => {
  it("primer año: desde cuándo hay datos y su nº 1", () => {
    expect(line(2017)).toBe("Tus primeros meses de datos: empezaste a registrar escuchas el 17 de julio. Tu primer nº 1: Lorde.");
  });
  it("sin nada especial: el nº 1 que repite y la canción de un día", () => {
    expect(line(2018)).toBe("Lorde sigue de nº 1, 2 años seguidos: 1 de cada 40 escuchas. El 21 de marzo pusiste «Bucle» 12 veces.");
  });
  it("récord de escuchas y nº 1 por primera vez", () => {
    expect(line(2019)).toBe("Tu año con más escuchas: 17.000. Taylor Swift llega a tu nº 1 por primera vez: 1 de cada 28 escuchas.");
  });
  it("un artista que manda como nunca; cambio fuerte de escuchas", () => {
    expect(line(2020)).toBe("26 % menos escuchas que en 2019. Taylor Swift sonó 1 de cada 8 escuchas: nadie ha mandado tanto en un año.");
  });
  it("la canción de un día solo si la pusiste 8 veces o más", () => {
    expect(line(2021)).toBe("Taylor Swift sigue de nº 1, 3 años seguidos: 1 de cada 16 escuchas.");
  });
  it("récord de descubrimientos", () => {
    expect(line(2022)).toMatch(/^El año en que más artistas nuevos descubriste: 1\.400\. Charli xcx llega/);
  });
  it("el género en que el año marca su máximo", () => {
    expect(line(2023)).toMatch(/^Tu año más pop: 60 % de lo que escuchaste\. Charli xcx sigue de nº 1, 2 años seguidos/);
  });
  it("el año más tranquilo (sin contar el primero ni el actual)", () => {
    expect(line(2024)).toMatch(/^Tu año más tranquilo: 9\.000 escuchas\. Fred again\.\. llega a tu nº 1/);
  });
  it("vuelve un nº 1 de antes", () => {
    expect(line(2025)).toBe("Lorde vuelve a tu nº 1, como en 2018.");
  });
  it("año en curso: sin récords a la baja", () => {
    expect(line(2026)).toBe("Año en curso. Charli xcx vuelve a tu nº 1, como en 2023.");
  });
});

describe("textos y parámetros", () => {
  it("parámetros de la URL", () => {
    const years = [2017, 2018, 2025, 2026];
    expect(parseViajeParams({}, years, TODAY)).toEqual({ scope: "dia", year: 2025, ageYear: 2026, current: 2026 });
    expect(parseViajeParams({ ventana: "mes", ano: "2018", edad: "2018" }, years, TODAY))
      .toEqual({ scope: "mes", year: 2018, ageYear: 2018, current: 2026 });
    // Año que no existe → el anterior; "edad" que no es el elegido → el actual
    expect(parseViajeParams({ ano: "1999", edad: "2017" }, years, TODAY)).toMatchObject({ year: 2025, ageYear: 2026 });
  });
  it("fechas y tiempo en palabras", () => {
    expect(longDate("2017-07-17")).toBe("17 de julio de 2017");
    expect(longDate("2017-07-17T09:43:37+00:00", false)).toBe("17 de julio");
    expect(sinceText("2017-07-17", TODAY)).toBe("9 años y 3 meses");
    expect(sinceText("2025-10-26", TODAY)).toBe("1 año");
    expect(sinceText("2026-09-01", TODAY)).toBe("1 mes");
    expect(agoText(2025, 2026)).toBe("hace 1 año");
    expect(agoText(2019, 2026)).toBe("hace 7 años");
    expect(joinNames(["A", "B", "C"])).toBe("A, B y C");
    expect(joinNames(["A"])).toBe("A");
  });
  it("introducción de Tal día como hoy", () => {
    expect(onThisDayIntro("dia", TODAY)).toBe("Lo que más sonó un 26 de octubre en cada uno de tus años.");
    expect(onThisDayIntro("semana", TODAY)).toBe("Lo que más sonó en la semana del 26 de octubre de cada año.");
    expect(onThisDayIntro("mes", TODAY)).toBe("Tu canción más escuchada de cada octubre.");
  });
  it("siguen sonando (singular, ninguno, todos, año en curso)", () => {
    const y = yr(2019, { plays: 1, top: [1, "A", 1], alive: 7 });
    expect(survivorsText(y, 2026)).toBe("De tus 20 artistas top de 2019, 7 siguen sonando este año.");
    expect(survivorsText({ ...y, top20_alive: 1 }, 2026)).toBe("De tus 20 artistas top de 2019, 1 sigue sonando este año.");
    expect(survivorsText({ ...y, top20_alive: 0 }, 2026)).toBe("De tus 20 artistas top de 2019, ninguno ha sonado este año.");
    expect(survivorsText({ ...y, top20_alive: 20 }, 2026)).toBe("Tus 20 artistas top de 2019 siguen sonando todos este año.");
    expect(survivorsText({ ...y, year: 2026, top20_alive: 18 }, 2026))
      .toBe("De tus 20 artistas top de este año, 18 siguen sonando en los últimos 3 meses.");
  });
});

describe("¿De qué año es tu música?", () => {
  it("la primera barra junta todo lo anterior a 1975 y se llega hasta el año de escucha", () => {
    const bars = ageBars([{ y: 1961, plays: 1 }, { y: 1975, plays: 1 }, { y: 2019, plays: 2 }], 2019);
    expect(bars[0]).toEqual({ y: 1975, pct: 50, label: "1975 o antes" });
    expect(bars.at(-1)).toEqual({ y: 2019, pct: 50, label: "2019" });
    expect(bars).toHaveLength(2019 - 1975 + 1);
  });
  it("frase: año en curso con la canción más antigua; años pasados comparados con hoy", () => {
    expect(ageLine(2026, 2026, 2022, { name: "Vieja", release_year: 1961 }, 2022))
      .toBe("La mitad de lo que escuchas este año salió en 2022 o después. Tu canción más antigua de 2026: «Vieja», de 1961.");
    expect(ageLine(2019, 2026, 2017, null, 2022))
      .toBe("En 2019 la mitad de lo que escuchabas había salido en 2017 o después: escuchabas música más reciente que hoy.");
    expect(ageLine(2019, 2026, 2013, null, 2022))
      .toBe("En 2019 la mitad de lo que escuchabas había salido en 2013 o después: hoy escuchas música más reciente que entonces.");
  });
});

describe("eras", () => {
  it("duración en palabras y meses de cada tramo", () => {
    expect(eraDuration("2017-07-01", "2019-06-30", TODAY)).toBe("2 años");
    expect(eraDuration("2019-07-01", "2022-12-31", TODAY)).toBe("3 años y 6 meses");
    expect(eraDuration("2024-07-01", null, TODAY)).toBe("2 años y 3 meses");
    expect(Math.round(eraMonths("2017-07-01", "2019-06-30", TODAY))).toBe(24);
    expect(Math.round(eraMonths("2024-07-01", null, TODAY))).toBe(28);
  });
});
