"use server";
// Acciones de la sección Playlists. Se ejecutan en el servidor de la web con
// la sesión de la usuaria: la base de datos comprueba en cada llamada que es
// la propietaria (api_playlist_request / api_playlist_job). La web no tiene
// claves de Spotify: la petición la atiende el servicio de ingesta.

import { createClient } from "@/lib/supabase/server";
import type { PlaylistJob } from "@/lib/types";

const MONTH = /^\d{4}-\d{2}-01$/;

export async function requestPlaylistJob(
  month: string, action: "check" | "create", allowIncomplete = false,
): Promise<{ jobId?: number; error?: string }> {
  if (!MONTH.test(month) || (action !== "check" && action !== "create")) return { error: "Petición no válida." };
  const supabase = await createClient();
  const { data, error } = await supabase.rpc("api_playlist_request", {
    p_month: month, p_action: action, p_allow_incomplete: allowIncomplete,
  });
  if (error) {
    console.error("[sona] api_playlist_request:", error.message);
    // Los mensajes de la base para casos previstos (mes vacío o futuro, servicio
    // sin configurar) son textos para la usuaria; el resto, genérico.
    return { error: error.code === "22023" || error.code === "55000" ? error.message : "No se ha podido enviar la petición." };
  }
  return { jobId: (data as { job_id: number }).job_id };
}

export async function readPlaylistJob(id: number): Promise<PlaylistJob | null> {
  if (!Number.isInteger(id)) return null;
  const supabase = await createClient();
  const { data, error } = await supabase.rpc("api_playlist_job", { p_id: id });
  if (error) {
    console.error("[sona] api_playlist_job:", error.message);
    return null;
  }
  return data as PlaylistJob | null;
}
