// "Te echan de menos" (artistas que te encantaban y llevan más de 6 meses
// sin sonar, con un enlace para escucharlos en Spotify) y "Han vuelto"
// (reencuentros del periodo tras mucho tiempo sin escucharlos).
import { Artwork } from "@/components/artwork";
import { Bone, Loading } from "@/components/skeleton";
import { TruncText } from "@/components/trunc-text";
import { getMissedArtists, getReturnedArtists } from "@/lib/data";
import { gapText, spotifyArtistUrl } from "@/lib/discover";
import { fmtInt } from "@/lib/format";
import { shortDay } from "@/lib/obsession";
import { monthYearLong } from "@/lib/period";
import type { PeriodKey } from "@/lib/types";

const PANEL = "flex min-w-0 flex-col gap-1.5 rounded-[18px] bg-superficie p-4 md:rounded-panel md:p-6";

export async function Missed({ today }: { today: string }) {
  const items = await getMissedArtists(today);
  return (
    <section aria-labelledby="extranan-h" className={`${PANEL} flex-[1_1_460px]`}>
      <h2 id="extranan-h" className="text-[17px] font-bold tracking-[-0.02em] md:text-[22px]">Te echan de menos</h2>
      <p className="mb-2 text-[13px] text-texto-2 md:text-sm">Artistas que te encantaban y llevan más de 6 meses sin sonar.</p>
      {items.length === 0 ? (
        <p className="text-sm text-texto-2">Ninguno: sigues escuchando a todos tus favoritos.</p>
      ) : (
        <ol className="m-0 flex list-none flex-col p-0">
          {items.map((m) => (
            <li key={m.artist_key} className="flex items-center gap-3 border-t border-divisor py-3 md:gap-3.5">
              <Artwork src={m.image_sm ?? m.image} alt={`Imagen de ${m.name}`} name={m.name} width={56} height={56} className="size-12 flex-none rounded-full md:size-14" />
              <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                <TruncText text={m.name} className="text-[15px] font-semibold md:text-base" />
                <span className="text-[13px] text-texto-2">
                  {fmtInt(m.total)} escuchas{m.best_rank && m.best_year ? ` · tu nº ${m.best_rank} de ${m.best_year}` : ""}
                </span>
                <span className="text-[13px] text-texto-2">Última vez: {monthYearLong(m.last_day)}</span>
              </span>
              <a
                href={spotifyArtistUrl(m.name, m.spotify_artist_id)}
                target="_blank"
                rel="noopener noreferrer"
                aria-label={`Escuchar a ${m.name} en Spotify (se abre en otra pestaña)`}
                className="flex min-h-11 flex-none items-center gap-1.5 rounded-full bg-elevado px-4 text-[13px] font-semibold text-texto no-underline"
              >
                <svg width="12" height="12" viewBox="0 0 16 16" aria-hidden="true"><path d="M4 2.5 L13 8 L4 13.5 Z" fill="currentColor" /></svg>
                <span className="max-sm:sr-only">Escuchar</span>
              </a>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

export async function Returned({ period, anchor, label }: { period: PeriodKey; anchor: string; label: string }) {
  const items = await getReturnedArtists(period, anchor);
  return (
    <section aria-labelledby="vuelto-h" className={`${PANEL} flex-[1_1_360px]`}>
      <h2 id="vuelto-h" className="text-[17px] font-bold tracking-[-0.02em] md:text-[22px]">Han vuelto</h2>
      <p className="mb-2 text-[13px] text-texto-2 md:text-sm">Reencuentros de {label}, tras más de 6 meses sin escucharlos.</p>
      {items.length === 0 ? (
        <p className="text-sm text-texto-2">Ningún reencuentro en este periodo.</p>
      ) : (
        <ol className="m-0 flex list-none flex-col p-0">
          {items.map((b) => (
            <li key={b.artist_key} className="flex items-center gap-3 border-t border-divisor py-3 md:gap-3.5">
              <Artwork src={b.image_sm ?? b.image} alt={`Imagen de ${b.name}`} name={b.name} width={56} height={56} className="size-12 flex-none rounded-full md:size-14" />
              <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                <TruncText text={b.name} className="text-[15px] font-semibold md:text-base" />
                <span className="text-[13px] text-texto-2">↺ {gapText(b.gap_days)} sin sonar · volvió el {shortDay(b.back_day)}</span>
                <span className="text-[13px] text-texto-2"><span className="font-bold text-texto">{fmtInt(b.plays)}</span> escuchas desde entonces</span>
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

export function ReunionsSkeleton() {
  return (
    <Loading label="los reencuentros">
      <div className="flex flex-wrap gap-3 md:gap-4">
        <Bone className="h-[380px] min-w-0 flex-[1_1_460px] rounded-panel" />
        <Bone className="h-[380px] min-w-0 flex-[1_1_360px] rounded-panel" />
      </div>
    </Loading>
  );
}
