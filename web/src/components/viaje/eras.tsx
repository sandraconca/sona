// "Tus eras": etapas en las que un género y unos pocos artistas mandaron
// (regla y nombres en la migración 0022), en una línea de tiempo con un ancho
// proporcional a su duración, y debajo tu canción nº 1 de cada año.
// En móvil, todo el bloque se desliza en horizontal.
import { Artwork } from "@/components/artwork";
import { Bone, Loading } from "@/components/skeleton";
import { TruncText } from "@/components/trunc-text";
import { getEras, getYearsOverview } from "@/lib/data";
import { groupInfo } from "@/lib/genres";
import { joinNames, monthYearShort } from "@/lib/viaje";

export async function Eras({ today }: { today: string }) {
  const [eras, years] = await Promise.all([getEras(), getYearsOverview(today)]);

  return (
    <section aria-labelledby="eras-h" className="flex flex-col gap-4 rounded-[18px] bg-superficie p-4 md:gap-5 md:rounded-panel md:p-6">
      <div>
        <h2 id="eras-h" className="text-[17px] font-bold tracking-[-0.02em] md:text-[22px]">Tus eras</h2>
        <p className="mt-1 text-[13px] text-texto-2 md:text-sm">
          Etapas en las que un género y un puñado de artistas mandaron en lo que escuchabas.
        </p>
      </div>
      <div tabIndex={0} role="region" aria-label="Tus eras y tus números 1 (se desplaza en horizontal)" className="sin-scrollbar -mx-4 overflow-x-auto px-4 md:mx-0 md:px-0">
        <div className="flex min-w-[900px] flex-col gap-3.5">
          <ol className="m-0 flex list-none gap-1 p-0">
            {eras.map((e) => {
              const g = groupInfo(e.group);
              const when = `${monthYearShort(e.from)} – ${e.to ? monthYearShort(e.to) : "hoy"}`;
              return (
                <li
                  key={e.from}
                  className="flex min-w-0 flex-col gap-2.5 rounded-[14px] border-t-4 bg-elevado p-3.5"
                  style={{ flex: `${e.semesters} 1 0`, borderTopColor: g.color }}
                >
                  <span className="flex items-center" aria-hidden="true">
                    {e.artists.slice(0, 2).map((a) => (
                      <Artwork
                        key={a.artist_key}
                        src={a.image}
                        alt=""
                        name={a.name}
                        width={44}
                        height={44}
                        className="-mr-2.5 size-11 rounded-full border-2 border-elevado"
                      />
                    ))}
                  </span>
                  <span className="text-[17px] font-bold tracking-[-0.01em]">{e.name}</span>
                  <span className="text-[13px] text-texto-2">
                    {when} · {g.short} {e.group_pct} %
                  </span>
                  <span className="text-[13px] leading-snug">{joinNames(e.artists.map((a) => a.name))}</span>
                </li>
              );
            })}
          </ol>
          <div>
            <h3 className="mb-2.5 mt-1.5 text-xs font-semibold uppercase tracking-[0.06em] text-texto-2">Tu canción nº 1 de cada año</h3>
            <ol className="m-0 grid list-none gap-2.5 p-0" style={{ gridTemplateColumns: `repeat(${years.length}, minmax(0, 1fr))` }}>
              {years.map((y) => (
                <li key={y.year} className="flex min-w-0 flex-col gap-1.5" title={`${y.year}: «${y.top_track.name}» · ${y.top_track.artist_name}`}>
                  <Artwork
                    src={y.top_track.cover}
                    alt={`Portada de ${y.top_track.album_name ?? y.top_track.name}`}
                    name={y.top_track.name}
                    width={120}
                    height={120}
                    className="aspect-square w-full rounded-miniatura"
                  />
                  <span className="text-[13px] font-bold">{y.year}</span>
                  <TruncText text={y.top_track.name} className="text-xs text-texto-2" />
                </li>
              ))}
            </ol>
          </div>
        </div>
      </div>
    </section>
  );
}

export function ErasSkeleton() {
  return (
    <Loading label="tus eras">
      <Bone className="h-[420px] rounded-panel" />
    </Loading>
  );
}
