import { describe, expect, it } from "vitest";

import { dataVersion, isStale, sourceAlertText, STALE_AFTER_MS } from "./freshness";
import type { UpdatedAt } from "./types";

const at = "2026-10-26T10:00:00Z";
const status: UpdatedAt = {
  analytics_refreshed_at: at, sync_checked_at: at,
  last_scrobble_at: "2026-10-25T20:00:00Z", today: "2026-10-26",
};

describe("estado de sincronización", () => {
  it("no confunde no haber escuchado música con un fallo del cron", () => {
    expect(isStale(status, Date.parse(at) + 15 * 60_000)).toBe(false);
  });
  it("avisa tras dos ciclos completos sin éxito", () => {
    expect(isStale(status, Date.parse(at) + STALE_AFTER_MS - 1)).toBe(false);
    expect(isStale(status, Date.parse(at) + STALE_AFTER_MS)).toBe(true);
  });
  it("no presenta fechas ausentes o inválidas como actualizadas", () => {
    expect(isStale({ ...status, sync_checked_at: null, analytics_refreshed_at: null }, Date.parse(at))).toBe(true);
    expect(isStale({ ...status, sync_checked_at: "invalid" }, Date.parse(at))).toBe(true);
  });
  it("tolera el despliegue anterior de la RPC", () => {
    expect(isStale({ ...status, sync_checked_at: undefined }, Date.parse(at))).toBe(false);
  });
  it("refresca al publicar vistas o cambiar de día, no en cada comprobación", () => {
    expect(dataVersion({ ...status, sync_checked_at: "2026-10-26T10:15:00Z" })).toBe(dataVersion(status));
    expect(dataVersion({ ...status, analytics_refreshed_at: "2026-10-26T10:15:00Z" })).not.toBe(dataVersion(status));
    expect(dataVersion({ ...status, today: "2026-10-27" })).not.toBe(dataVersion(status));
  });
});

describe("aviso de ListenBrainz", () => {
  it("solo aparece si la sincronización lo ha detectado", () => {
    expect(sourceAlertText(status)).toBeNull();
    expect(sourceAlertText({ ...status, source_alert: null })).toBeNull();
  });
  it("da la última escucha en hora de Madrid y lo que ha visto Spotify", () => {
    const text = sourceAlertText({
      ...status, source_alert: { last_listen_at: "2026-12-09T09:51:22+00:00", spotify_plays: 12 },
    });
    expect(text).toBe("ListenBrainz no trae escuchas desde el 9/12 a las 10:51. Spotify ha registrado 12 escuchas desde entonces.");
  });
  it("tolera una fecha ausente y el singular", () => {
    expect(sourceAlertText({ ...status, source_alert: { last_listen_at: null, spotify_plays: 1 } }))
      .toBe("ListenBrainz no trae escuchas. Spotify ha registrado 1 escucha desde entonces.");
  });
});
