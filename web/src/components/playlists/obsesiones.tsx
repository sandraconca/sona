// Presentación de Playlists. Los datos, el orden, el congelado y las acciones
// siguen viniendo de las mismas funciones; aquí solo se organiza la pantalla.
import type { CSSProperties } from "react";

import { Artwork } from "@/components/artwork";
import { MonthPicker, type CalendarMonth } from "@/components/playlists/month-picker";
import { PlaylistActions } from "@/components/playlists/playlist-actions";
import { PlaylistCard, PlaylistMosaic } from "@/components/playlists/playlist-card";
import { PlaylistSongs } from "@/components/playlists/playlist-songs";
import { ScrollRow } from "@/components/scroll-row";
import { Bone, Loading } from "@/components/skeleton";
import { TruncText } from "@/components/trunc-text";
import { fmtInt } from "@/lib/format";
import { madridDate, playlistDuration, playlistName, tieText } from "@/lib/playlists";
import type { MonthlyObsession, PlaylistTrack } from "@/lib/types";

const SECTION_TITLE = "text-[13px] font-semibold uppercase tracking-[0.06em] text-texto-2";

export function PlaylistsHeader({ created, ready }: { created: number; ready: number }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-5">
      <div className="max-w-[640px]">
        <h1 className="text-[30px] font-bold leading-[1.1] tracking-[-0.025em] md:text-4xl">Playlists</h1>
        <p className="mt-2 text-[15px] leading-relaxed text-texto-2">
          Listas que Sona prepara con tus escuchas. Nada se crea solo: tú decides cuáles pasan a tu Spotify.
        </p>
      </div>
      <dl className="flex gap-7">
        {[{ value: created, label: "creadas en tu Spotify" }, { value: ready, label: "listas para crear" }].map((stat) => (
          <div key={stat.label} className="flex flex-col-reverse gap-1">
            <dt className="text-[13px] text-texto-2">{stat.label}</dt>
            <dd className="text-[28px] font-extrabold leading-none tracking-[-0.03em]">{fmtInt(stat.value)}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

export function Obsesiones({ o, months, today, blocked }: {
  o: MonthlyObsession;
  months: CalendarMonth[];
  today: string;
  blocked: boolean;
}) {
  const complete = o.playlist?.status === "complete";
  const status = o.state === "en_curso" ? "● En curso" : o.state === "pendiente" ? "Últimas escuchas"
    : complete ? "✓ En tu Spotify" : "Lista para crear";
  const statusNote = o.state !== "congelado" ? "Guárdala cuando quieras; podrás guardar sus cambios."
    : complete ? "Selección definitiva · guardada en Spotify" : null;
  const tie = tieText(o.tie);
  const cut = tie ? o.tie?.cut_plays : null;

  return (
    <PlaylistCard labelledBy="mes-h" header={
      <>
        <PlaylistMosaic tracks={o.tracks} />
        <div className="min-w-0 flex-1 basis-[calc(100%-108px)] md:basis-[260px]">
          <p className="text-[11px] font-semibold uppercase tracking-[0.06em] text-texto-2 md:text-xs">Mensual · hasta 30, mín. 2 escuchas</p>
          <h3 id="mes-h" className="mt-1.5 text-[22px] font-extrabold leading-[1.1] tracking-[-0.03em] md:text-[28px]">
            {playlistName(o.month)}
          </h3>
          <p className="mt-1.5 text-[13px] text-texto-2">
            {o.tracks.length} canciones · <span title="Duración aproximada, escuchando cada canción una sola vez">≈ {playlistDuration(o.tracks)}</span>
            {/* Sona la crea privada; una vez creada puedes hacerla pública en Spotify */}
            {!o.playlist?.playlist_id && " · privada"}
          </p>
          <div className="mt-2.5 flex flex-wrap items-center gap-x-2 gap-y-1.5">
            <span className="rounded-full bg-elevado px-2.5 py-[5px] text-xs font-bold">{status}</span>
            {statusNote && <span className="text-[13px] leading-normal text-texto-2">{statusNote}</span>}
          </div>
        </div>
        <div className="flex w-full flex-wrap items-center gap-2.5 md:w-auto md:max-w-full md:justify-end">
          <MonthPicker months={months} selected={o.month} today={today} />
          <div className="w-full min-w-0 md:w-auto"><PlaylistActions key={o.month} o={o} blocked={blocked}
            target={{ kind: "obsesiones_mensuales", period: o.month, name: playlistName(o.month), changing: o.state !== "congelado" }} /></div>
        </div>
      </>
    }>
      <PlaylistSongs key={o.month} count={o.tracks.length}>
        {o.tracks.length === 0 ? <p className="py-2 text-sm text-texto-2">Ese mes no tiene canciones con al menos 2 escuchas.</p> : (
          <>
            <PlaylistTrackList tracks={o.tracks} cut={cut} />
            <p className="mt-3 text-xs leading-relaxed text-texto-2">Cifra = escuchas en el mes. Solo entran las que han sonado al menos 2 veces.{tie ? ` ${tie}` : ""}</p>
          </>
        )}
      </PlaylistSongs>
    </PlaylistCard>
  );
}

/** Lista de canciones en dos columnas (una en móvil). `cut`: escuchas del corte, para marcar los empates. */
export function PlaylistTrackList({ tracks, cut = null }: { tracks: PlaylistTrack[]; cut?: number | null }) {
  return (
    <ol className="m-0 grid list-none auto-rows-[52px] grid-cols-1 gap-x-8 p-0 md:grid-flow-col md:grid-cols-2 md:grid-rows-[repeat(var(--playlist-rows),52px)]"
      style={{ "--playlist-rows": Math.ceil(tracks.length / 2) } as CSSProperties}>
      {tracks.map((track) => (
        <li key={track.track_key} className="flex min-w-0 items-center gap-3 border-b border-divisor">
          <span className="w-5 flex-none text-right text-[13px] font-semibold text-texto-2">{track.rank}</span>
          <Artwork src={track.cover} alt="" name={track.name} width={36} height={36} className="size-9 flex-none rounded-md" />
          <span className="flex min-w-0 flex-1 flex-col gap-0.5">
            <TruncText text={track.name} className="block! truncate text-sm font-semibold leading-[18px]" />
            <TruncText text={track.artist_name} className="block! truncate text-xs leading-4 text-texto-2" />
          </span>
          <span className="flex flex-none flex-col items-end gap-0.5 text-right">
            <span className="text-[13px] font-bold" aria-label={`${track.plays} ${track.plays === 1 ? "escucha" : "escuchas"}`}>{fmtInt(track.plays)}</span>
            {!track.spotify_track_id
              ? <span className="text-[10px] font-semibold text-texto-2" title="Sin ID de Spotify: no se puede añadir">Sin ID</span>
              : cut === track.plays && <span className="text-[10px] text-texto-2">empate</span>}
          </span>
        </li>
      ))}
    </ol>
  );
}

export function PlaylistSelections() {
  const selections = [
    ["Descubrimientos del mes", "Una canción de cada artista nuevo, empezando por los que te engancharon."],
    ["Te echan de menos", "Lo mejor de los artistas que te encantaban y llevan meses sin sonar."],
    ["Tal día como hoy", "Lo que sonaba por estas fechas en cada uno de tus años."],
  ];
  return (
    <section aria-labelledby="selecciones-h" className="flex flex-col gap-3.5">
      <div className="flex items-baseline justify-between gap-3"><h2 id="selecciones-h" className={SECTION_TITLE}>Selecciones</h2><span className="text-[13px] text-texto-2">Próximamente</span></div>
      <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {selections.map(([title, description]) => (
          <li key={title} className="rounded-[18px] bg-superficie px-4 py-3.5 md:px-5 md:py-4">
            <h3 className="text-[15px] font-semibold">{title}</h3>
            <p className="mt-1 text-[13px] leading-relaxed text-texto-2">{description}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Una playlist ya guardada en Spotify, sea del tipo que sea. */
export type CreatedItem = { key: string; title: string; tracks: PlaylistTrack[]; url: string; updatedAt: string };

export function CreatedPlaylists({ playlists }: { playlists: CreatedItem[] }) {
  return (
    <section aria-labelledby="creadas-h" className="flex min-w-0 flex-col gap-3.5">
      <h2 id="creadas-h" className={SECTION_TITLE}>Ya en tu Spotify</h2>
      {playlists.length ? (
        <ScrollRow label="Playlists creadas desde Sona (se desplaza en horizontal)" className="-mx-4 px-4 md:mx-0 md:px-0">
          <ul className="m-0 flex w-max list-none gap-3 p-0 md:gap-4">
            {playlists.map((o) => (
              <li key={o.key}>
                <a href={o.url} target="_blank" rel="noopener noreferrer"
                  className="flex w-[292px] items-center gap-3.5 rounded-[18px] bg-superficie p-3.5 text-texto no-underline hover:bg-elevado">
                  <PlaylistMosaic tracks={o.tracks} small />
                  <span className="flex min-w-0 flex-1 flex-col gap-1">
                    <span className="text-sm font-semibold leading-snug">{o.title}</span>
                    <span className="text-xs text-texto-2">Guardada el {madridDate(o.updatedAt)}</span>
                    <span className="text-xs font-semibold">Abrir en Spotify <span aria-hidden="true">↗</span><span className="sr-only"> (otra pestaña)</span></span>
                  </span>
                </a>
              </li>
            ))}
          </ul>
        </ScrollRow>
      ) : <p className="text-sm text-texto-2">Las playlists que crees desde Sona aparecerán aquí.</p>}
    </section>
  );
}

export function ObsesionesSkeleton() {
  return (
    <Loading label="tus playlists">
      <div className="flex flex-col gap-8">
        <Bone className="h-[100px] w-full rounded-panel" />
        <Bone className="h-[220px] w-full rounded-panel" />
        <Bone className="h-[150px] w-full rounded-panel" />
      </div>
    </Loading>
  );
}
