import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { MonthlyObsession } from "@/lib/types";
import { PlaylistActions, type PlaylistTarget } from "./playlist-actions";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn() }) }));
vi.mock("@/app/(app)/playlists/actions", () => ({
  readPlaylistJob: vi.fn(), requestPlaylistJob: vi.fn(),
}));

const current: MonthlyObsession = {
  month: "2026-10-01", state: "en_curso", frozen_at: null, freeze_at: "2026-11-03T23:00:00Z",
  tie: null, playlist: null, last_check: null, active_job: null,
  tracks: [{ rank: 1, track_key: 1, plays: 5, minutes: 20, last_played: "2026-10-27T10:00:00Z",
    name: "Una canción", artist_name: "Un artista", album_name: null, cover: null, spotify_track_id: "track1" }],
};

function render(o = current, blocked = false) {
  const target: PlaylistTarget = { kind: "obsesiones_mensuales", period: o.month, name: "octubre 2026", changing: o.state !== "congelado" };
  return renderToStaticMarkup(createElement(PlaylistActions, { o, target, blocked }));
}

describe("guardar playlists antes y después del congelado", () => {
  it("permite guardar el mes actual, sin esperar a la fecha de congelado", () => {
    const html = render();
    expect(html.match(/<button[^>]*>Guardar en Spotify<\/button>/)?.[0]).toBeDefined();
    expect(html.match(/<button[^>]*>Guardar en Spotify<\/button>/)?.[0]).not.toContain('disabled=""');
    expect(html).not.toContain("Se podrá crear");
  });

  it("permite guardar durante las 72 h de llegada de escuchas tardías", () => {
    expect(render({ ...current, state: "pendiente" }).match(/<button[^>]*>Guardar en Spotify<\/button>/)?.[0])
      .not.toContain('disabled=""');
  });

  it("una playlist ya guardada ofrece guardar cambios y abrir su mismo enlace", () => {
    const html = render({ ...current, playlist: {
      status: "complete", playlist_id: "same-list", url: "https://open.spotify.com/playlist/same-list",
      name: "octubre 2026", tracks_expected: 1, tracks_added: 1, excluded: [],
      last_error: null, created_at: "2026-10-26T10:00:00Z", updated_at: "2026-10-27T10:00:00Z",
    } });
    expect(html.match(/<button[^>]*>Guardar cambios<\/button>/)?.[0]).not.toContain('disabled=""');
    expect(html).toContain('href="https://open.spotify.com/playlist/same-list"');
    expect(html).toContain("Último guardado:");
  });

  it("sigue impidiendo guardar sin autorización o sin canciones", () => {
    for (const html of [render(current, true), render({ ...current, tracks: [] })]) {
      expect(html.match(/<button[^>]*>Guardar en Spotify<\/button>/)?.[0]).toContain('disabled=""');
    }
  });
});
