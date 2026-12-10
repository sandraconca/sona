// "Ahora suena": la canción actual (o la última) según Spotify, desde el 09/12/2026.
// Last.fm exige Pro para leer y la web no tiene claves de Spotify: la función
// api_now_playing() de la base devuelve lo último que dijo Spotify y, si tiene
// más de un minuto, pide al servicio de ingesta que lo actualice (lo verá la
// siguiente consulta, 30 s después). Sin nada sonando: la última escucha.
import "server-only";

import { DEMO } from "@/lib/demo-config";
import { demoMeta } from "@/lib/demo";
import { createClient } from "@/lib/supabase/server";

export type NowPlaying = {
  nowPlaying: boolean; // true = suena ahora mismo
  track: string;
  artist: string;
  album: string | null;
  image: string | null; // portada (la web pide el tamaño con sizedImage)
  playedAt: string | null; // si no suena: cuándo fue la última
};

/** Sin caché: la función de la base ya limita las consultas a Spotify (1 por minuto). */
export async function getNowPlaying(): Promise<NowPlaying | null> {
  if (DEMO) return (await demoMeta()).now_playing; // demo: la última escucha de 2025
  const supabase = await createClient();
  const { data, error } = await supabase.rpc("api_now_playing");
  if (error) {
    console.error("[sona] api_now_playing:", error.message);
    return null;
  }
  return (data as NowPlaying | null) ?? null;
}
