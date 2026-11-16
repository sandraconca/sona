// Playlists de tus eras (16/11/2026): una por cada era de Viaje en el tiempo,
// con sus 50 canciones más escuchadas. Se llaman como sus años («2017-2019»).
// Ninguna se congela: la era actual sigue cambiando y se guarda con
// «Guardar cambios» cuando la propietaria quiera. Mismo armazón y mismas
// acciones que las mensuales; aquí solo cambia la cabecera.
import { PlaylistTrackList } from "@/components/playlists/obsesiones";
import { PlaylistActions } from "@/components/playlists/playlist-actions";
import { PlaylistCard, PlaylistMosaic } from "@/components/playlists/playlist-card";
import { PlaylistSongs } from "@/components/playlists/playlist-songs";
import { eraSpan, playlistDuration } from "@/lib/playlists";
import type { EraPlaylist } from "@/lib/types";

const SECTION_TITLE = "text-[13px] font-semibold uppercase tracking-[0.06em] text-texto-2";

export function EraPlaylists({ eras, blocked }: { eras: EraPlaylist[]; blocked: boolean }) {
  return (
    <section aria-labelledby="eras-h" className="flex flex-col gap-3 md:gap-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id="eras-h" className={SECTION_TITLE}>Tus eras</h2>
        <p className="text-[13px] text-texto-2">Las de Viaje en el tiempo: 50 canciones de cada una.</p>
      </div>
      {eras.length === 0
        ? <p className="text-sm text-texto-2">Aún no hay eras: aparecen cuando hay al menos un año de escuchas.</p>
        : eras.map((era) => <EraCard key={era.era_from} era={era} blocked={blocked} />)}
    </section>
  );
}

function EraCard({ era, blocked }: { era: EraPlaylist; blocked: boolean }) {
  const complete = era.playlist?.status === "complete";
  const titleId = `era-${era.era_from}`;
  return (
    <PlaylistCard labelledBy={titleId} header={
      <>
        <PlaylistMosaic tracks={era.tracks} />
        <div className="min-w-0 flex-1 basis-[calc(100%-108px)] md:basis-[260px]">
          <p className="text-[11px] font-semibold uppercase tracking-[0.06em] text-texto-2 md:text-xs">Era · tus 50 más escuchadas</p>
          <h3 id={titleId} className="mt-1.5 text-[22px] font-extrabold leading-[1.1] tracking-[-0.03em] md:text-[28px]">{era.name}</h3>
          <p className="mt-1.5 text-[13px] text-texto-2">
            {era.era_name} · {eraSpan(era.era_from, era.era_to)} · {era.tracks.length} canciones ·{" "}
            <span title="Duración aproximada, escuchando cada canción una sola vez">≈ {playlistDuration(era.tracks)}</span>
            {/* Sona la crea privada; una vez creada puedes hacerla pública en Spotify */}
            {!era.playlist?.playlist_id && " · privada"}
          </p>
          {(era.is_open || complete) && (
            <div className="mt-2.5 flex flex-wrap items-center gap-x-2 gap-y-1.5">
              <span className="rounded-full bg-elevado px-2.5 py-[5px] text-xs font-bold">{era.is_open ? "● En curso" : "✓ En tu Spotify"}</span>
              {era.is_open && (
                <span className="text-[13px] leading-normal text-texto-2">
                  {complete ? "Sigue cambiando: «Guardar cambios» la actualiza en Spotify." : "Sigue cambiando: guárdala cuando quieras."}
                </span>
              )}
            </div>
          )}
        </div>
        <div className="w-full min-w-0 md:w-auto">
          <PlaylistActions o={era} blocked={blocked}
            target={{ kind: "eras", period: era.era_from, name: era.name, changing: era.is_open }} />
        </div>
      </>
    }>
      <PlaylistSongs count={era.tracks.length}>
        <PlaylistTrackList tracks={era.tracks} />
        <p className="mt-3 text-xs leading-relaxed text-texto-2">
          Cifra = escuchas durante la era. Orden: escuchas; si empatan, minutos y escucha más reciente.
        </p>
      </PlaylistSongs>
    </PlaylistCard>
  );
}
