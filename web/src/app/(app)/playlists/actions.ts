"use server";
// Acciones de la sección Playlists. Se ejecutan en el servidor de la web con
// la sesión de la usuaria: la base de datos comprueba en cada llamada que es
// la propietaria (api_playlist_request, api_era_playlist_request y
// api_playlist_job). La web no tiene claves de Spotify: la petición la atiende
// el servicio de ingesta.

import { DEMO } from "@/lib/demo-config";
import { createClient } from "@/lib/supabase/server";
import type { PlaylistJob, PlaylistKind } from "@/lib/types";

const MONTH = /^\d{4}-\d{2}-01$/;
const DAY = /^\d{4}-\d{2}-\d{2}$/;

/** Pide comprobar o guardar una playlist. `period`: el mes («AAAA-MM-01») o el inicio de la era. */
export async function requestPlaylistJob(
  kind: PlaylistKind, period: string, action: "check" | "create", allowIncomplete = false,
): Promise<{ jobId?: number; error?: string }> {
  if (DEMO) return { error: "En la demo no se guardan playlists en Spotify." };
  if (action !== "check" && action !== "create") return { error: "Petición no válida." };
  if (kind === "obsesiones_mensuales" ? !MONTH.test(period) : kind !== "eras" || !DAY.test(period)) {
    return { error: "Petición no válida." };
  }
  const supabase = await createClient();
  // Cada tipo tiene su función en la base (cada una valida su periodo)
  const { data, error } = kind === "eras"
    ? await supabase.rpc("api_era_playlist_request", { p_from: period, p_action: action, p_allow_incomplete: allowIncomplete })
    : await supabase.rpc("api_playlist_request", { p_month: period, p_action: action, p_allow_incomplete: allowIncomplete });
  if (error) {
    console.error(`[sona] petición de playlist (${kind}):`, error.message);
    // Los mensajes de la base para casos previstos (mes vacío o futuro, servicio
    // sin configurar) son textos para la usuaria; el resto, genérico.
    return { error: error.code === "22023" || error.code === "55000" ? error.message : "No se ha podido enviar la petición." };
  }
  return { jobId: (data as { job_id: number }).job_id };
}

export async function readPlaylistJob(id: number): Promise<PlaylistJob | null> {
  if (DEMO || !Number.isInteger(id)) return null;
  const supabase = await createClient();
  const { data, error } = await supabase.rpc("api_playlist_job", { p_id: id });
  if (error) {
    console.error("[sona] api_playlist_job:", error.message);
    return null;
  }
  return data as PlaylistJob | null;
}
