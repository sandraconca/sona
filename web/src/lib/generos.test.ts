import { describe, expect, it } from "vitest";

import {
  dayHeadline, franjaShares, genreHeadline, genreTitle, groupInsight, groupShares, heardMacros, microMove,
  parseGenreParams, ptsText, quarterLabel, risingGroup, topGroup, varietyBeatsText,
} from "./generos";
import type { GenreFranjaRow } from "./types";

const OCT = { "Indie y alternativa": 33, Pop: 28, "Electrónica y baile": 12, "Hip hop y rap": 9, "Folk, country y cantautor": 7, "Rock y punk": 6, "Latina, urbana y flamenco": 5 };
const SEP = { "Indie y alternativa": 27, Pop: 32, "Electrónica y baile": 9, "Hip hop y rap": 11, "Folk, country y cantautor": 8, "Rock y punk": 7, "Latina, urbana y flamenco": 6 };

describe("parámetros y repartos", () => {
  it("lee la URL", () => {
    expect(parseGenreParams()).toEqual({ all: false, slug: "mes", group: null, river: "abs" });
    expect(parseGenreParams("siempre", "pop", "pct")).toEqual({ all: true, slug: undefined, group: "pop", river: "pct" });
    expect(parseGenreParams("ano", "nada")).toMatchObject({ slug: "ano", group: null });
  });
  it("agrupa macrogéneros en los 7 colores", () => {
    const s = groupShares(OCT);
    expect(s.find((x) => x.key === "indie")!.pct).toBe(33);
    expect(s.find((x) => x.key === "resto")!.plays).toBe(9);   // hip hop va a «Resto»
    expect(topGroup(OCT)).toBe("indie");
    expect(topGroup(SEP)).toBe("pop");
  });
  it("macrogéneros que sonaron (≥ 3 escuchas)", () => {
    expect(heardMacros(OCT)).toEqual({ n: 7, missingText: "Faltan 5, entre ellos R&B y ambient" });
    expect(heardMacros({ ...OCT, "R&B, soul y jazz": 3, "Ambient, experimental y clásica": 5, Otros: 4 }).missingText)
      .toBe("Sin bandas sonoras ni reggae");
  });
  it("puntos, género en auge, trimestres y variedad", () => {
    expect(ptsText(33, 27)).toBe("▲ 6 pts");
    expect(ptsText(7, 8)).toBe("▼ 1 pt");
    expect(ptsText(5, 5.2)).toBe("= igual");
    expect(risingGroup(OCT, SEP)).toEqual({ key: "indie", pts: 6 });
    expect(risingGroup(OCT, {})).toBeNull();
    expect(quarterLabel("2025-07-01")).toBe("3T 2025");
    expect(varietyBeatsText(72, "month")).toBe("más variado que el 72 % de tus meses");
    expect(genreTitle("Octubre")).toBe("Géneros de octubre");
    expect(genreTitle("Semana pasada")).toBe("Géneros de la semana pasada");
    expect(genreTitle(null)).toBe("Tus géneros de siempre");
  });
});

describe("frases", () => {
  it("titular: cambio de nº 1, sigue mandando, siempre", () => {
    expect(genreHeadline(OCT, SEP, null)).toBe("El indie le quita al pop el primer puesto, con el 33 %.");
    expect(genreHeadline(SEP, { ...SEP, "Electrónica y baile": 4 }, null)).toBe("El pop sigue mandando, con el 32 %; la electrónica sube 5 puntos.");
    expect(genreHeadline(SEP, SEP, null)).toBe("El pop sigue mandando, con el 32 %, sin grandes cambios.");
    expect(genreHeadline(OCT, {}, 2017)).toBe("El indie manda en tu historial: 33 % de tus escuchas desde 2017.");
  });

  const rows: GenreFranjaRow[] = [
    { franja: 2, macro: "Indie y alternativa", plays: 41 }, { franja: 2, macro: "Pop", plays: 26 }, { franja: 2, macro: "Electrónica y baile", plays: 4 },
    { franja: 3, macro: "Indie y alternativa", plays: 32 }, { franja: 3, macro: "Pop", plays: 30 }, { franja: 3, macro: "Electrónica y baile", plays: 9 },
    { franja: 4, macro: "Indie y alternativa", plays: 20 }, { franja: 4, macro: "Pop", plays: 26 }, { franja: 4, macro: "Electrónica y baile", plays: 26 },
  ];
  it("tu día en géneros: géneros distintos, todas las franjas con datos nombradas", () => {
    expect(dayHeadline(franjaShares(rows))).toBe(
      "Por la mañana y por la tarde manda el indie; por la noche, el pop. " +
      "Por la noche, la electrónica es el 36 % de lo que suena, frente al 9,2 % en el resto del día.",
    );
    expect(dayHeadline(franjaShares([]))).toBe("Pocas escuchas para repartirlas por franjas.");
  });

  // Cada franja con indie/pop; "mad" = escuchas de indie de madrugada (0 = ninguna)
  const even = (mad: number): GenreFranjaRow[] => [
    ...(mad ? [{ franja: 1 as const, macro: "Indie y alternativa", plays: mad }] : []),
    ...([2, 3, 4] as const).flatMap((f) => [
      { franja: f, macro: "Indie y alternativa", plays: 30 }, { franja: f, macro: "Pop", plays: 10 },
    ]),
  ];
  it("«a todas horas» solo si las cuatro franjas tienen 30 escuchas o más", () => {
    expect(dayHeadline(franjaShares(even(30)))).toBe("El indie manda a todas horas.");
    expect(dayHeadline(franjaShares(even(8))))
      .toBe("El indie manda por la mañana, por la tarde y por la noche; de madrugada solo hubo 8 escuchas.");
    const sept: GenreFranjaRow[] = [
      { franja: 2, macro: "Pop", plays: 40 }, { franja: 2, macro: "Indie y alternativa", plays: 10 },
      { franja: 3, macro: "Pop", plays: 40 }, { franja: 3, macro: "Indie y alternativa", plays: 10 },
      { franja: 4, macro: "Indie y alternativa", plays: 6 },
    ];
    expect(dayHeadline(franjaShares(sept)))
      .toBe("El pop manda por la mañana y por la tarde; por la noche solo hubo 6 escuchas y de madrugada ninguna.");
  });
  it("«el resto del día» cuenta las cuatro franjas, aunque alguna tenga menos de 30 escuchas", () => {
    const withNight = [...rows, { franja: 1 as const, macro: "Electrónica y baile", plays: 10 }];
    // Madrugada (10 escuchas) no se destaca, pero sí entra en el resto: (13 + 10) / (142 + 10) = 15 %
    expect(dayHeadline(franjaShares(withNight))).toBe(
      "Por la mañana y por la tarde manda el indie; por la noche, el pop. " +
      "Por la noche, la electrónica es el 36 % de lo que suena, frente al 15 % en el resto del día.",
    );
  });

  const base = { topArtist: null, groupPlays: 93, periodLabel: "de octubre" };
  it("ficha: llegar al nº 1", () => {
    const fr = franjaShares(rows);
    expect(groupInsight({
      ...base, group: "indie", curPct: 33, prevPct: 27, isTop: true, prevTop: "pop",
      topArtist: { name: "Nora Kai", plays: 40 }, franjas: fr,
    })).toBe("Sube 6 puntos y le quita el nº 1 al pop. Nora Kai pone el 43 % de octubre.");
    expect(groupInsight({ ...base, group: "indie", curPct: 33, prevPct: 27, isTop: true, prevTop: "electronica", franjas: fr }))
      .toBe("Sube 6 puntos y le quita el nº 1 a la electrónica.");
    // Sin nº 1 en el periodo anterior (no hubo escuchas)
    expect(groupInsight({ ...base, group: "indie", curPct: 33, prevPct: 0, isTop: true, prevTop: null, franjas: fr }))
      .toBe("Sube 33 puntos y se coloca en el nº 1.");
    // Llega al nº 1 aunque baje (los demás bajan más)
    expect(groupInsight({ ...base, group: "indie", curPct: 30, prevPct: 31, isTop: true, prevTop: "pop", franjas: fr }))
      .toBe("Le quita el nº 1 al pop.");
    // Ya era el nº 1: solo el cambio
    expect(groupInsight({ ...base, group: "indie", curPct: 36, prevPct: 33, isTop: true, prevTop: "indie", franjas: fr }))
      .toBe("Sube 3 puntos frente al periodo anterior.");
  });
  it("ficha: hora a la que suena y «Resto»", () => {
    const fr = franjaShares(rows);
    expect(groupInsight({
      group: "electronica", curPct: 12, prevPct: 12, isTop: false, prevTop: "indie", topArtist: { name: "A", plays: 5 },
      groupPlays: 39, franjas: fr, periodLabel: "de octubre",
    })).toBe("Suena sobre todo por la noche: el 67 % de sus escuchas.");
    expect(groupInsight({
      group: "resto", curPct: 9, prevPct: null, isTop: false, prevTop: null, topArtist: null,
      groupPlays: 0, franjas: fr, periodLabel: "de siempre",
    })).toBe("Hip hop, R&B, ambient y todo lo que no encaja en los seis grandes.");
  });
  it("movimiento de un microgénero", () => {
    expect(microMove(1, 3).symbol).toBe("▲");
    expect(microMove(4, 2).symbol).toBe("▼");
    expect(microMove(5, 5).symbol).toBe("=");
    expect(microMove(6, null).symbol).toBe("NUEVO");
    expect(microMove(6, 80).symbol).toBe("NUEVO");
  });
});
