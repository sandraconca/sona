// Sección Playlists (Fase 6): listas que Sona prepara con tus escuchas y que
// tú decides crear en tu Spotify. Nunca se crean solas. De momento,
// «Obsesiones mensuales»; la sección admite más tipos (las de estaciones)
// como nuevas entradas de KINDS (lib/playlists.ts).
// URL: /playlists?m=2026-09
import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";

import { Obsesiones, ObsesionesSkeleton } from "@/components/playlists/obsesiones";
import { getPlaylistMonths, getSpotifyAuthStatus, getToday } from "@/lib/data";
import { authNotice, KINDS, pickMonth } from "@/lib/playlists";

export const metadata: Metadata = { title: "Playlists" };

type SearchParams = Promise<{ m?: string }>;

export default function PlaylistsPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <>
      <div>
        <h1 className="text-[30px] font-bold leading-[1.1] tracking-[-0.025em] md:text-4xl">Playlists</h1>
        <p className="mt-2 max-w-[640px] text-[15px] text-texto-2 md:text-base">
          Listas que Sona prepara con tus escuchas. Tú decides cuáles crear en tu Spotify: nunca se crean solas.
        </p>
      </div>
      <Suspense fallback={<ObsesionesSkeleton />}>
        <Playlists searchParams={searchParams} />
      </Suspense>
    </>
  );
}

async function Playlists({ searchParams }: { searchParams: SearchParams }) {
  const { m } = await searchParams;
  // Datos sin caché (el estado de una playlist cambia al crearla): render en cada petición
  await connection();
  const today = await getToday();
  const [months, auth] = await Promise.all([getPlaylistMonths(today), getSpotifyAuthStatus()]);
  const selected = pickMonth(m, months);
  const notice = authNotice(auth);
  const kind = KINDS[0];

  return (
    <>
      {notice && (
        <section role={notice.level === "error" ? "alert" : "status"} aria-label="Autorización de Spotify" className="flex flex-col gap-1.5 rounded-kpi bg-superficie p-4 md:px-[22px]">
          <p className="text-[15px] font-semibold">{notice.level === "error" ? "✕ " : "⚠ "}{notice.text}</p>
          <p className="text-[13px] leading-normal text-texto-2">
            Se hace desde tu ordenador: en la carpeta <code>ingest</code>, ejecuta{" "}
            <code>python -m sona_ingest spotify-auth</code> y acepta en Spotify. Pasos en <code>docs/spotify-autorizacion.md</code>.
          </p>
        </section>
      )}
      <section aria-labelledby="kind-h" className="flex flex-col gap-3 md:gap-4">
        <div>
          <h2 id="kind-h" className="text-xl font-bold tracking-[-0.02em] md:text-[28px] md:tracking-[-0.025em]">{kind.title}</h2>
          <p className="mt-1 text-[13px] text-texto-2 md:text-sm">
            {kind.blurb} Ordenadas por escuchas; si empatan, por minutos y por la escucha más reciente, como en Tops.
          </p>
        </div>
        {selected ? (
          <Obsesiones selected={selected} months={months} today={today} blocked={notice?.level === "error"} />
        ) : (
          <p className="text-sm text-texto-2">Aún no hay meses con escuchas.</p>
        )}
      </section>
    </>
  );
}
