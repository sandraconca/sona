// Sección Playlists (Fase 6): listas que Sona prepara con tus escuchas y que
// tú decides crear en tu Spotify. Nunca se crean solas. De momento,
// «Obsesiones mensuales» y, desde el 16/11/2026, las de tus eras.
// URL: /playlists?m=2026-09
import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";

import { EraPlaylists } from "@/components/playlists/eras";
import { type CreatedItem, CreatedPlaylists, Obsesiones, ObsesionesSkeleton, PlaylistSelections, PlaylistsHeader } from "@/components/playlists/obsesiones";
import { getEraPlaylists, getMonthlyObsession, getPlaylistMonths, getSpotifyAuthStatus, getToday } from "@/lib/data";
import { authNotice, pickMonth, playlistName } from "@/lib/playlists";
import { DEMO } from "@/lib/demo-config";

export const metadata: Metadata = { title: "Playlists" };

type SearchParams = Promise<{ m?: string }>;

export default function PlaylistsPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <Suspense fallback={<ObsesionesSkeleton />}>
      <Playlists searchParams={searchParams} />
    </Suspense>
  );
}

async function Playlists({ searchParams }: { searchParams: SearchParams }) {
  const { m } = await searchParams;
  // Datos sin caché (el estado de una playlist cambia al crearla): render en cada petición
  await connection();
  const today = await getToday();
  const [months, auth, eras] = await Promise.all([getPlaylistMonths(today), getSpotifyAuthStatus(), getEraPlaylists()]);
  const selected = pickMonth(m, months);
  // En la demo no se guarda nada en Spotify: botones desactivados y un aviso propio
  const notice = DEMO ? null : authNotice(auth);
  const blocked = DEMO || notice?.level === "error";
  // API existente: detalles de las creadas para portadas y fecha; de los
  // meses sin congelar para desactivar los que no tienen escuchas.
  const needed = [...new Set([
    ...(selected ? [selected] : []),
    ...months.filter((month) => month.playlist_status === "complete" || !month.frozen).map((month) => month.month),
  ])];
  const details = new Map(await Promise.all(needed.map(async (month) => [month, await getMonthlyObsession(month, today)] as const)));
  const calendar = months.map((month) => ({ ...month, hasData: month.frozen || !!details.get(month.month)?.tracks.length }));
  // «Ya en tu Spotify»: mensuales y de eras juntas, la última guardada primero
  const created: CreatedItem[] = [
    ...[...details.values()].filter((o) => o.playlist?.status === "complete" && o.playlist.url)
      .map((o) => ({ key: `m-${o.month}`, title: playlistName(o.month), tracks: o.tracks, url: o.playlist!.url!, updatedAt: o.playlist!.updated_at })),
    ...eras.filter((e) => e.playlist?.status === "complete" && e.playlist.url)
      .map((e) => ({ key: `e-${e.era_from}`, title: e.name, tracks: e.tracks, url: e.playlist!.url!, updatedAt: e.playlist!.updated_at })),
  ].sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
  const completeCount = months.filter((month) => month.playlist_status === "complete").length
    + eras.filter((e) => e.playlist?.status === "complete").length;
  const readyCount = calendar.filter((month) => month.hasData && month.playlist_status !== "complete").length
    + eras.filter((e) => e.tracks.length > 0 && e.playlist?.status !== "complete").length;

  return (
    <>
      <PlaylistsHeader created={completeCount} ready={readyCount} />
      {notice && (
        <section role={notice.level === "error" ? "alert" : "status"} aria-label="Autorización de Spotify" className="flex flex-col gap-1.5 rounded-kpi bg-superficie p-4 md:px-[22px]">
          <p className="text-[15px] font-semibold">{notice.level === "error" ? "✕ " : "⚠ "}{notice.text}</p>
          <details><summary className="flex min-h-11 cursor-pointer items-center text-[13px] font-semibold">Cómo renovar la autorización</summary>
            <p className="text-[13px] leading-normal text-texto-2">Desde tu ordenador, en la carpeta <code>ingest</code>, ejecuta <code>python -m sona_ingest spotify-auth</code> y acepta en Spotify. Pasos en <code>docs/spotify-autorizacion.md</code>.</p>
          </details>
        </section>
      )}
      {DEMO && (
        <p role="note" className="rounded-kpi bg-superficie p-4 text-sm text-texto-2 md:px-[22px]">
          En la demo no se guardan playlists en Spotify: los botones están desactivados.
        </p>
      )}
      <section aria-labelledby="kind-h" className="flex flex-col gap-3 md:gap-4">
        <h2 id="kind-h" className="text-[13px] font-semibold uppercase tracking-[0.06em] text-texto-2">Por periodo</h2>
        {selected ? (
          <Obsesiones o={details.get(selected)!} months={calendar} today={today} blocked={blocked} />
        ) : (
          <p className="text-sm text-texto-2">Aún no hay meses con escuchas.</p>
        )}
      </section>
      <EraPlaylists eras={eras} blocked={blocked} />
      <PlaylistSelections />
      <CreatedPlaylists playlists={created} />
      <p className="border-t border-divisor pt-4 text-xs leading-relaxed text-texto-2">
        Puedes guardar el mes en curso y actualizar la misma playlist con «Guardar cambios». Solo cambia en Spotify cuando tú la guardas.
        La selección definitiva se congela 72 horas después de terminar el mes, para que entren las últimas escuchas.
        Orden: escuchas; si empatan, minutos y escucha más reciente, como en Tops.
      </p>
    </>
  );
}
