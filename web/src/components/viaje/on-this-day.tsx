// "Tal día como hoy": la canción que más sonó en esta misma fecha (o en su
// semana, o en su mes) en cada uno de tus años, en una fila que se desliza.
import Link from "next/link";

import { Artwork } from "@/components/artwork";
import { ScrollRow } from "@/components/scroll-row";
import { Bone, Loading } from "@/components/skeleton";
import { TruncText } from "@/components/trunc-text";
import { getOnThisDay } from "@/lib/data";
import { fmtInt } from "@/lib/format";
import type { OnThisDayScope } from "@/lib/types";
import { SCOPES, agoText, onThisDayIntro } from "@/lib/viaje";

const GROUP = "flex rounded-full bg-elevado p-[3px]";
const pill = (on: boolean) =>
  `flex min-h-[38px] flex-1 items-center justify-center rounded-full px-4 text-[13px] no-underline md:flex-none ${
    on ? "bg-segmento-activo font-semibold text-texto shadow-[var(--segmento-sombra)]" : "font-medium text-texto-2 hover:text-texto"
  }`;

export async function OnThisDay({ scope, today, hrefWith }: {
  scope: OnThisDayScope;
  today: string;
  hrefWith: (changes: Record<string, string | null>) => string;
}) {
  const items = await getOnThisDay(today, scope);
  const current = Number(today.slice(0, 4));
  const s = SCOPES.find((x) => x.key === scope)!;

  return (
    <section aria-labelledby="hoy-h" className="flex flex-col gap-3 md:gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="hoy-h" className="text-xl font-bold tracking-[-0.02em] md:text-[28px] md:tracking-[-0.025em]">Tal día como hoy</h2>
          <p className="mt-1 text-[13px] text-texto-2 md:text-sm">{onThisDayIntro(scope, today)}</p>
        </div>
        <div role="group" aria-label="Ventana de tiempo" className={`${GROUP} w-full md:w-auto`}>
          {SCOPES.map((x) => (
            <Link
              key={x.key}
              href={hrefWith({ ventana: x.key === "dia" ? null : x.key })}
              scroll={false}
              aria-current={x.key === scope ? "true" : undefined}
              className={pill(x.key === scope)}
            >
              {x.label}
            </Link>
          ))}
        </div>
      </div>
      {items.length === 0 ? (
        <p className="text-sm text-texto-2">Aún no tienes un año entero de datos: vuelve dentro de unos meses.</p>
      ) : (
        <ScrollRow label="Tus años, del más reciente al más antiguo (se desplaza en horizontal)" className="-mx-4 px-4 pb-1.5 md:mx-0 md:px-0">
          <ol className="m-0 flex w-max list-none gap-3 p-0 md:gap-3.5">
            {items.map((d) => (
              <li key={d.year} className="flex w-[132px] flex-none flex-col gap-2 md:w-40">
                <span className="flex items-baseline justify-between gap-2">
                  <span className="text-lg font-extrabold tracking-[-0.03em] md:text-[22px]">{d.year}</span>
                  <span className="text-xs text-texto-2">{agoText(d.year, current)}</span>
                </span>
                {d.track_key && d.name ? (
                  <>
                    <Artwork
                      src={d.cover_url}
                      alt={`Portada de ${d.album_name ?? d.name}`}
                      name={d.name}
                      width={160}
                      height={160}
                      className="size-[132px] rounded-xl md:size-40"
                    />
                    <span className="flex min-w-0 flex-col gap-0.5">
                      <TruncText text={d.name} className="text-sm font-semibold md:text-[15px]" />
                      <TruncText text={d.artist_name ?? ""} className="text-[13px] text-texto-2" />
                      <span className="text-[13px] text-texto-2">
                        <span className="font-bold text-texto">{fmtInt(d.plays)}</span> {d.plays === 1 ? "escucha" : "escuchas"} {s.unit}
                      </span>
                    </span>
                  </>
                ) : (
                  <span className="flex size-[132px] items-center justify-center rounded-xl border border-dashed border-eje p-4 text-center text-[13px] leading-snug text-texto-2 md:size-40">
                    {s.empty}
                  </span>
                )}
              </li>
            ))}
          </ol>
        </ScrollRow>
      )}
    </section>
  );
}

export function OnThisDaySkeleton() {
  return (
    <Loading label="tal día como hoy">
      <div className="flex flex-col gap-4">
        <Bone className="h-8 w-64" />
        <div className="flex gap-3.5 overflow-hidden">
          {[0, 1, 2, 3, 4, 5].map((i) => <Bone key={i} className="h-[250px] w-40 flex-none rounded-xl" />)}
        </div>
      </div>
    </Loading>
  );
}
