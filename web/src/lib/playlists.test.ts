import { describe, expect, it } from "vitest";

import { authNotice, eraSpan, madridDateTime, pickMonth, playlistAvailableDate, playlistDuration, playlistName, stateLine, tieText } from "./playlists";
import type { PlaylistMonth } from "./types";

const months: PlaylistMonth[] = [
  { month: "2026-08-01", frozen: true, playlist_status: null, playlist_url: null },
  { month: "2026-09-01", frozen: true, playlist_status: "complete", playlist_url: "u" },
  { month: "2026-10-01", frozen: false, playlist_status: null, playlist_url: null },
];

describe("playlists", () => {
  it("la duración cuenta una vez cada canción, no todas sus escuchas", () => {
    expect(playlistDuration([{ plays: 10, minutes: 40 }, { plays: 2, minutes: 6 }])).toBe("7 min");
    expect(playlistDuration([{ plays: 5, minutes: 300 }])).toBe("1 h");
    expect(playlistDuration([{ plays: 2, minutes: 150 }])).toBe("1 h 15 min");
    expect(playlistDuration([{ plays: 0, minutes: 0 }])).toBe("0 min");
  });

  it("fechas de una era", () => {
    expect(eraSpan("2017-07-01", "2019-06-30")).toBe("jul 2017 – jun 2019");
    expect(eraSpan("2024-07-01", null)).toBe("jul 2024 – hoy");
  });

  it("el botón muestra la fecha de disponibilidad en Madrid", () => {
    expect(playlistAvailableDate("2026-11-03T23:00:00Z")).toBe("4 nov");
  });

  it("nombre en Spotify y mes elegido", () => {
    expect(playlistName("2026-10-01")).toBe("octubre 2026");
    expect(pickMonth(undefined, months)).toBe("2026-10-01");      // incluido el mes en curso
    expect(pickMonth("2026-10", months)).toBe("2026-10-01");
    expect(pickMonth("2030-01", months)).toBe("2026-10-01");
    expect(pickMonth("nada", [])).toBeNull();
  });

  it("estado del mes (hora de Madrid)", () => {
    expect(madridDateTime("2026-11-03T23:00:00Z")).toBe("4 de noviembre a las 00:00");
    expect(stateLine({ state: "en_curso", freeze_at: "2026-11-03T23:00:00Z", frozen_at: null }))
      .toBe("Puedes guardarla ya y volver a guardar sus cambios. La selección definitiva se congelará el 4 de noviembre a las 00:00.");
    expect(stateLine({ state: "pendiente", freeze_at: "2026-11-03T23:00:00Z", frozen_at: null }))
      .toBe("Puedes guardarla mientras entran las últimas escuchas. La selección definitiva se congelará el 4 de noviembre a las 00:00.");
    expect(stateLine({ state: "congelado", freeze_at: "x", frozen_at: "2026-10-26T15:37:15Z" }))
      .toBe("Selección congelada el 26 oct 2026: así quedó el mes.");
  });

  it("empate solo si afecta al puesto 30", () => {
    expect(tieText({ cut_plays: 3, tied_total: 19, tied_in: 18 }))
      .toBe("Empate en el puesto 30: 19 canciones tienen 3 escuchas y entran 18, por minutos escuchados y, si siguen empatadas, por la escucha más reciente.");
    expect(tieText({ cut_plays: 8, tied_total: 1, tied_in: 1 })).toBeNull();
    expect(tieText(null)).toBeNull();
  });

  it("avisos de la autorización de Spotify", () => {
    const now = new Date("2026-10-26T12:00:00Z");
    const ok = { authorized_at: "2026-10-26T00:00:00Z", expires_at: "2027-04-26T00:00:00Z", can_create_playlists: true, can_modify_public: true, auth_error: null };
    expect(authNotice(ok, now)).toBeNull();
    expect(authNotice({ ...ok, can_create_playlists: false }, now)?.text).toMatch(/Falta autorizar/);
    expect(authNotice({ ...ok, expires_at: "2026-11-05T00:00:00Z" }, now)).toEqual({
      level: "aviso",
      text: "La autorización de Spotify caduca en 10 días (el 5 nov 2026). Renuévala antes para no interrumpir nada.",
    });
    expect(authNotice({ ...ok, auth_error: { at: "x" } }, now)?.level).toBe("error");
    // Sin permiso para playlists públicas: aviso que no bloquea
    expect(authNotice({ ...ok, can_modify_public: false }, now)).toEqual({
      level: "aviso",
      text: "Para guardar cambios en una playlist que hayas hecho pública en Spotify, vuelve a autorizar Spotify en Sona.",
    });
  });
});
