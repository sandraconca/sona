// "Joyas ocultas": tus artistas con menos oyentes en Last.fm entre los que
// escuchas a menudo, y el medidor del índice mainstream (periodo frente al
// año anterior), con su etiqueta en palabras.
import { Artwork } from "@/components/artwork";
import { Bone, Loading } from "@/components/skeleton";
import { TruncText } from "@/components/trunc-text";
import { getDiscoveryKpis, getHiddenGems } from "@/lib/data";
import { mainstreamLabel, shareText } from "@/lib/discover";
import { fmtInt } from "@/lib/format";
import type { PeriodKey } from "@/lib/types";

export async function Gems({ period, anchor, label }: { period: PeriodKey; anchor: string; label: string }) {
  const [gems, k] = await Promise.all([getHiddenGems(anchor), getDiscoveryKpis(period, anchor)]);
  const cur = k.mainstream_cur;
  const prev = k.mainstream_prev_year;
  const capLabel = label.charAt(0).toUpperCase() + label.slice(1);

  return (
    <section aria-labelledby="joyas-h" className="flex flex-col gap-4 rounded-[18px] bg-superficie p-4 md:gap-5 md:rounded-panel md:p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 id="joyas-h" className="text-[17px] font-bold tracking-[-0.02em] md:text-[22px]">Joyas ocultas</h2>
          <p className="mt-1 text-[13px] text-texto-2 md:text-sm">Tus artistas con menos oyentes en Last.fm entre los que escuchas a menudo.</p>
        </div>
        {cur !== null && (
          <div className="flex min-w-[240px] flex-[0_1_420px] flex-col gap-2">
            <div className="flex justify-between text-xs text-texto-2"><span>Nicho</span><span>Mainstream</span></div>
            <div
              role="img"
              aria-label={`Índice mainstream de 0 a 100: ${label} ${cur} (${mainstreamLabel(cur)})${prev !== null ? `, todo ${k.prev_year} ${prev}` : ""}.`}
              className="relative h-2.5 rounded-full bg-gradient-to-r from-elevado to-barra-previa"
            >
              {prev !== null && <span className="absolute -top-[5px] h-5 w-0.5 bg-texto-2" style={{ left: `${prev}%` }} />}
              <span className="absolute -top-[7px] -ml-3 size-6 rounded-full border-[3px] border-superficie bg-acento" style={{ left: `${cur}%` }} />
            </div>
            <div aria-hidden="true" className="relative h-[18px] text-xs">
              <span className="absolute -translate-x-full whitespace-nowrap pr-2 font-bold" style={{ left: `${cur}%` }}>{capLabel} · {cur}</span>
              {prev !== null && Math.abs(prev - cur) >= 1 && (
                <span className="absolute whitespace-nowrap pl-2 text-texto-2" style={{ left: `${prev}%` }}>{k.prev_year} · {prev}</span>
              )}
            </div>
          </div>
        )}
      </div>
      {gems.length === 0 ? (
        <p className="text-sm text-texto-2">Todavía no hay datos de oyentes suficientes.</p>
      ) : (
        <ol className="m-0 grid list-none grid-cols-1 gap-2.5 p-0 sm:grid-cols-2 md:grid-cols-[repeat(auto-fit,minmax(240px,1fr))] md:gap-3">
          {gems.map((g) => {
            const share = shareText(g.my_plays, g.global_plays);
            return (
              <li key={g.artist_key} className="flex min-w-0 items-center gap-3.5 rounded-kpi bg-elevado p-3.5">
                <Artwork src={g.image ?? g.image_sm} alt={`Imagen de ${g.name}`} name={g.name} width={60} height={60} className="size-[60px] flex-none rounded-full" />
                <span className="flex min-w-0 flex-col gap-0.5">
                  <TruncText text={g.name} className="text-[15px] font-bold md:text-base" />
                  <span className="text-[13px] text-texto-2">{fmtInt(g.listeners)} oyentes en el mundo</span>
                  {share && <span className="text-[13px]">{share}</span>}
                </span>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}

export function GemsSkeleton() {
  return (
    <Loading label="las joyas ocultas">
      <Bone className="h-[240px] rounded-panel" />
    </Loading>
  );
}
