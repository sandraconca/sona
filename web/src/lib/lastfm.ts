// "Ahora suena": la canción actual (o la última) según Last.fm.
// Solo servidor: la API key de Last.fm no sale nunca al navegador.
import "server-only";

import { cacheLife } from "next/cache";

export type NowPlaying = {
  nowPlaying: boolean; // true = suena ahora mismo
  track: string;
  artist: string;
  album: string | null;
  image: string | null; // portada pequeña (64 px)
  playedAt: string | null; // si no suena: cuándo fue la última
};

// Last.fm devuelve esta imagen (estrella gris) cuando no tiene portada.
const PLACEHOLDER = "2a96cbd8b46e442fc41c2b86b821562f";

type LastfmImage = { size: string; "#text": string };
type LastfmTrack = {
  name: string;
  artist: { "#text": string };
  album: { "#text": string };
  image?: LastfmImage[];
  date?: { uts: string };
  "@attr"?: { nowplaying?: string };
};

/** Consulta Last.fm como mucho una vez cada 30 s (la respuesta es la misma para todos). */
export async function getNowPlaying(): Promise<NowPlaying | null> {
  "use cache";
  cacheLife({ stale: 30, revalidate: 30, expire: 60 });

  const params = new URLSearchParams({
    method: "user.getRecentTracks",
    user: process.env.LASTFM_USER!,
    api_key: process.env.LASTFM_API_KEY!,
    format: "json",
    limit: "1",
  });
  const res = await fetch(`https://ws.audioscrobbler.com/2.0/?${params}`, {
    headers: { "User-Agent": "sona-web/0.1 (dashboard personal)" },
  });
  if (!res.ok) return null;
  const json = await res.json();
  const raw = json?.recenttracks?.track;
  const t: LastfmTrack | undefined = Array.isArray(raw) ? raw[0] : raw;
  if (!t) return null;

  const img = t.image?.find((i) => i.size === "medium")?.["#text"] || null;
  return {
    nowPlaying: t["@attr"]?.nowplaying === "true",
    track: t.name,
    artist: t.artist["#text"],
    album: t.album?.["#text"] || null,
    image: img && !img.includes(PLACEHOLDER) ? img : null,
    playedAt: t.date ? new Date(Number(t.date.uts) * 1000).toISOString() : null,
  };
}
