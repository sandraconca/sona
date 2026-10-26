// "Tus eras" como una discografía: cada era es un disco, con una portada en
// mosaico (sus 4 álbumes más escuchados), su nombre, el género que mandó, su
// duración y sus 3 canciones como la contracara de un vinilo. Debajo, una
// línea de tiempo fina con un tramo por era, proporcional a lo que duró (la
// actual, en acento). Regla y nombres de las eras: migraciones 0022 y 0024.
// Sin tarjetas ni franjas de color: el color del género solo va en el
// cuadradito junto a su nombre.
//
// En móvil, los discos (y su línea de tiempo) forman una fila que se desliza.
// Después va "Tu canción nº 1 de cada año".
import { Artwork } from "@/components/artwork";
import { ScrollRow } from "@/components/scroll-row";
import { Bone, Loading } from "@/components/skeleton";
import { TruncText } from "@/components/trunc-text";
import { getEras, getYearsOverview } from "@/lib/data";
import { groupInfo } from "@/lib/genres";
import type { Era } from "@/lib/types";
import { eraDuration, eraMonths, monthYearShort } from "@/lib/viaje";

const H2 = "text-xl font-bold tracking-[-0.02em] md:text-[28px] md:tracking-[-0.025em]";

/** Portada: 2×2 con los álbumes de la era (huecos neutros si hay menos de 4). */
function Mosaic({ era }: { era: Era }) {
  const tiles = [0, 1, 2, 3].map((i) => era.albums[i] ?? null);
  const names = era.albums.map((a) => a.name);
  return (
    <div
      role="img"
      aria-label={`Portada de la era: ${names.join(", ")}`}
      className="grid aspect-square w-full grid-cols-2 grid-rows-2 gap-0.5 overflow-hidden rounded-[10px] shadow-[0_12px_32px_rgba(0,0,0,0.28)]"
    >
      {tiles.map((a, i) =>
        a ? (
          <Artwork key={i} src={a.cover} alt="" name={a.name} width={150} height={150} className="size-full" />
        ) : (
          <span key={i} aria-hidden="true" className="bg-elevado" />
        ),
      )}
    </div>
  );
}

export async function Eras({ today }: { today: string }) {
  const [eras, years] = await Promise.all([getEras(), getYearsOverview(today)]);
  const months = eras.map((e) => eraMonths(e.from, e.to, today));
  const total = months.reduce((a, b) => a + b, 0);

  return (
    <>
      <section aria-labelledby="eras-h" className="flex flex-col gap-3 md:gap-4">
        <div>
          <h2 id="eras-h" className={H2}>Tus eras</h2>
          <p className="mt-1 text-[13px] text-texto-2 md:text-sm">
            Tu historia contada como una discografía: cada etapa es un disco, con las portadas y las canciones que la definieron.
          </p>
        </div>
        <div tabIndex={0} role="region" aria-label="Tus eras (se desplaza en horizontal)" className="sin-scrollbar -mx-4 overflow-x-auto px-4 pb-1.5 md:mx-0 md:overflow-visible md:px-0">
          <div className="flex w-max flex-col gap-5 md:w-auto">
            <ol
              className="m-0 grid list-none gap-4 p-0 md:gap-6"
              style={{ gridTemplateColumns: `repeat(${eras.length}, minmax(0, 1fr))` }}
            >
              {eras.map((e, i) => {
                const g = groupInfo(e.group);
                const current = !e.to;
                const when = current ? "ahora" : `${monthYearShort(e.from)} – ${monthYearShort(e.to!)}`;
                return (
                  <li key={e.from} className="flex w-[220px] min-w-0 flex-col gap-3 md:w-auto">
                    <Mosaic era={e} />
                    <div className="flex flex-col gap-1">
                      <span className={`text-xs font-semibold uppercase tracking-[0.06em] ${current ? "text-acento-texto" : "text-texto-2"}`}>
                        Era {i + 1} · {when}
                      </span>
                      <TruncText as="h3" text={e.name} lines={2} className="text-lg font-bold leading-tight tracking-[-0.015em] md:text-xl" />
                      <span className="flex items-center gap-1.5 text-[13px] text-texto-2">
                        <span aria-hidden="true" className="size-2 flex-none rounded-[2px]" style={{ background: g.color }} />
                        {g.short} {e.group_pct} % · {eraDuration(e.from, e.to, today)}
                      </span>
                    </div>
                    <ol aria-label={`Canciones más escuchadas de «${e.name}»`} className="m-0 flex list-none flex-col gap-2.5 border-t border-divisor p-0 pt-3">
                      {e.tracks.map((t, k) => (
                        <li key={t.track_key} className="flex min-w-0 gap-3">
                          <span aria-hidden="true" className="w-3 flex-none text-[13px] tabular-nums text-texto-2">{k + 1}</span>
                          <span className="flex min-w-0 flex-col">
                            <TruncText text={t.name} className="text-sm font-semibold" />
                            <TruncText text={t.artist_name} className="text-[13px] text-texto-2" />
                          </span>
                        </li>
                      ))}
                    </ol>
                  </li>
                );
              })}
            </ol>

            {/* Línea de tiempo: un tramo por era, proporcional a su duración */}
            <div aria-hidden="true" className="flex flex-col gap-2">
              <div className="flex h-1.5 gap-1">
                {eras.map((e, i) => (
                  <span
                    key={e.from}
                    className={`rounded-full ${e.to ? "bg-barra-previa" : "bg-acento"}`}
                    style={{ flex: `${months[i] / total} 1 0` }}
                  />
                ))}
              </div>
              <div className="flex gap-1 text-xs text-texto-2">
                {eras.map((e, i) => (
                  <span key={e.from} className="flex min-w-0 justify-between gap-2" style={{ flex: `${months[i] / total} 1 0` }}>
                    <span className="whitespace-nowrap">{monthYearShort(e.from)}</span>
                    {!e.to && <span className="whitespace-nowrap">hoy</span>}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>
      </section>

      <section aria-labelledby="numero1-h" className="flex flex-col gap-3">
        <h2 id="numero1-h" className="text-xs font-semibold uppercase tracking-[0.06em] text-texto-2">Tu canción nº 1 de cada año</h2>
        <ScrollRow label="Tu canción nº 1 de cada año (se desplaza en horizontal)" className="-mx-4 px-4 md:mx-0 md:px-0">
          <ol className="m-0 grid min-w-[720px] list-none gap-2.5 p-0" style={{ gridTemplateColumns: `repeat(${years.length}, minmax(0, 1fr))` }}>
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
        </ScrollRow>
      </section>
    </>
  );
}

export function ErasSkeleton() {
  return (
    <Loading label="tus eras">
      <div className="flex flex-col gap-4">
        <Bone className="h-8 w-40" />
        <div className="flex gap-6 overflow-hidden">
          {[0, 1, 2, 3].map((i) => <Bone key={i} className="aspect-square w-[220px] flex-none rounded-[10px] md:w-auto md:flex-1" />)}
        </div>
      </div>
    </Loading>
  );
}
