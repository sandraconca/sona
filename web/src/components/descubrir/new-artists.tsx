// "Nuevos en …": artistas que sonaron por primera vez en tu vida durante el
// periodo, con su flechazo, sus escuchas, el enganche (símbolo + texto) y
// «Llegó por» cuando Spotify lo dice (solo desde el 24/10/2026).
import Link from "next/link";

import { Artwork } from "@/components/artwork";
import { Bone, Loading } from "@/components/skeleton";
import { TruncText } from "@/components/trunc-text";
import { getDiscoveries } from "@/lib/data";
import { hookOf } from "@/lib/discover";
import { fmtInt } from "@/lib/format";
import { shortDay } from "@/lib/obsession";
import type { PeriodKey } from "@/lib/types";

const SHOWN = 10;
const GROUP = "flex rounded-full bg-elevado p-[3px]";
const pill = (on: boolean) =>
  `flex min-h-[38px] items-center rounded-full px-4 text-[13px] no-underline ${
    on ? "bg-segmento-activo font-semibold text-texto shadow-[var(--segmento-sombra)]" : "font-medium text-texto-2 hover:text-texto"
  }`;

export async function NewArtists({ period, anchor, label, sort, hrefWith }: {
  period: PeriodKey;
  anchor: string;
  label: string;   // "octubre", "esta semana", "2026"
  sort: "plays" | "recent";
  hrefWith: (changes: Record<string, string | null>) => string;
}) {
  const all = await getDiscoveries(period, anchor, sort);
  const items = all.slice(0, SHOWN);   // dos filas en escritorio; el recuento cuenta todos
  const total = all[0]?.total ?? 0;
  const hooked = all[0]?.hooked ?? 0;

  return (
    <section aria-labelledby="nuevos-h" className="flex flex-col gap-3 md:gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="nuevos-h" className="text-xl font-bold tracking-[-0.02em] md:text-[28px] md:tracking-[-0.025em]">Nuevos en {label}</h2>
          <p className="mt-1 text-[13px] text-texto-2 md:text-sm">
            Artistas que sonaron por primera vez en tu vida.
            {total > 0 && (
              <>
                {" "}<span className="font-bold text-texto">{fmtInt(hooked)} de {fmtInt(total)}</span> ya te han enganchado
                {total > items.length ? ` (se muestran los ${items.length} con más ${sort === "recent" ? "recientes" : "escuchas"})` : ""}.
              </>
            )}
          </p>
        </div>
        {total > 1 && (
          <div role="group" aria-label="Ordenar descubrimientos" className={GROUP}>
            <Link href={hrefWith({ o: null })} aria-current={sort === "plays" ? "true" : undefined} className={pill(sort === "plays")}>Más escuchados</Link>
            <Link href={hrefWith({ o: "recientes" })} aria-current={sort === "recent" ? "true" : undefined} className={pill(sort === "recent")}>Más recientes</Link>
          </div>
        )}
      </div>

      {items.length === 0 ? (
        <p className="rounded-panel bg-superficie p-5 text-sm text-texto-2">Ningún artista nuevo en este periodo.</p>
      ) : (
        <ol className="m-0 grid list-none grid-cols-2 gap-2.5 p-0 md:grid-cols-[repeat(auto-fill,minmax(180px,1fr))] md:gap-4">
          {items.map((a) => {
            const hook = hookOf(a.days);
            return (
              <li key={a.artist_key} className="flex min-w-0 flex-col gap-3 rounded-[18px] bg-superficie p-3.5 md:rounded-panel md:p-4">
                <div className="relative self-center">
                  <Artwork
                    src={a.image}
                    alt={a.has_photo ? `Foto de ${a.name}` : `Portada de un álbum de ${a.name}`}
                    name={a.name}
                    width={128}
                    height={128}
                    className="size-24 rounded-full md:size-32"
                  />
                  <span className="absolute -right-1.5 bottom-1 rounded-full bg-acento-texto px-2 py-0.5 text-[11px] font-extrabold tracking-[0.04em] text-fondo">
                    NUEVO
                  </span>
                </div>
                <div className="flex min-w-0 flex-col gap-0.5">
                  <TruncText text={a.name} className="text-[15px] font-bold md:text-base" />
                  <TruncText text={`Desde el ${shortDay(a.first_day)} con «${a.first_song}»`} lines={2} className="text-[13px] text-texto-2" />
                </div>
                <div className="flex flex-col gap-1.5 border-t border-divisor pt-2.5 text-[13px]">
                  <span>
                    <span className="font-bold">{fmtInt(a.plays)}</span>{" "}
                    <span className="text-texto-2">escuchas · {a.days === 1 ? "1 día" : `${a.days} días distintos`}</span>
                  </span>
                  <span className={`font-semibold ${hook.strong ? "text-texto" : "text-texto-2"}`}>{hook.text}</span>
                  {a.arrival && <span className="text-texto-2">Llegó por: {a.arrival}</span>}
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}

export function NewArtistsSkeleton() {
  return (
    <Loading label="los artistas nuevos">
      <div className="flex flex-col gap-4">
        <Bone className="h-8 w-60" />
        <div className="grid grid-cols-2 gap-2.5 md:grid-cols-5 md:gap-4">
          {[0, 1, 2, 3, 4].map((i) => <Bone key={i} className="h-[260px] rounded-panel" />)}
        </div>
      </div>
    </Loading>
  );
}
