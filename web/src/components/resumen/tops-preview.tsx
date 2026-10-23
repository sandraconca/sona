// "Lo más escuchado": artistas, álbumes y canciones del periodo. El nº 1 con
// imagen grande; del 2 al 5 en lista con miniatura y su movimiento.
import Link from "next/link";

import { Bone, Loading } from "@/components/skeleton";
import { getTop } from "@/lib/data";
import { fmtInt, movementLabel } from "@/lib/format";
import { largeImage, smallImage } from "@/lib/images";
import type { PeriodKey, TopEntity, TopItem } from "@/lib/types";

const COLUMNS: { entity: TopEntity; title: string }[] = [
  { entity: "artist", title: "Artistas" },
  { entity: "album", title: "Álbumes" },
  { entity: "track", title: "Canciones" },
];

function Movement({ item, strong = false }: { item: TopItem; strong?: boolean }) {
  const m = movementLabel(item.movement, item.movement_n);
  if (item.movement === "new") {
    return (
      <span title={m.title} className="rounded-full bg-melocoton px-[9px] py-1 text-[11px] font-bold tracking-[0.06em] text-melocoton-texto">
        NUEVO<span className="sr-only">: {m.title.toLowerCase()}</span>
      </span>
    );
  }
  return (
    <span title={m.title} className={`text-[13px] font-bold ${strong ? "text-tinta" : "text-tinta-3"}`}>
      <span aria-hidden="true">{m.text}</span>
      <span className="sr-only">{m.title}</span>
    </span>
  );
}

function alt(entity: TopEntity, item: TopItem) {
  return entity === "artist" ? `Foto de ${item.name}` : `Portada de ${item.name}`;
}

function Column({ entity, title, items }: { entity: TopEntity; title: string; items: TopItem[] }) {
  const [first, ...rest] = items;
  const round = entity === "artist" ? "rounded-full" : "rounded-miniatura";
  const playsText = (i: TopItem) =>
    entity === "artist" ? `${fmtInt(i.plays)} escuchas` : `${i.subtitle ?? ""} · ${fmtInt(i.plays)}`;

  return (
    <div className="flex flex-col gap-3.5">
      <h3 className="text-xs font-bold uppercase tracking-[0.12em] text-tinta-2">{title}</h3>
      {!first ? (
        <p className="text-[15px] text-tinta-2">Sin escuchas en este periodo.</p>
      ) : (
        <>
          <div className="relative">
            {largeImage(first) ? (
              <img src={largeImage(first)!} alt={alt(entity, first)} className="block h-[230px] w-full rounded-destacada object-cover" />
            ) : (
              <div aria-hidden="true" className="h-[230px] w-full rounded-destacada bg-barra-previa" />
            )}
            <span className="absolute left-3.5 top-3.5 flex h-[34px] min-w-[34px] items-center justify-center rounded-full bg-white px-2.5 font-display text-base font-bold">
              1<span className="sr-only">º</span>
            </span>
          </div>
          <div className="flex items-baseline justify-between gap-2">
            <span className="min-w-0 font-display text-2xl font-semibold tracking-[-0.03em]">{first.name}</span>
            <span className="whitespace-nowrap text-[13px] text-tinta-2">
              {entity === "artist" ? `${fmtInt(first.plays)} escuchas` : fmtInt(first.plays)} · <Movement item={first} strong />
            </span>
          </div>
          {entity !== "artist" && first.subtitle && <p className="-mt-3 text-[13px] text-tinta-2">{first.subtitle}</p>}
          <ol start={2} className="m-0 list-none p-0">
            {rest.map((i) => (
              <li key={i.key} className="flex items-center gap-3 border-t border-tinta/12 py-[9px]">
                <span className="w-4 font-display font-semibold text-tinta-2">{i.rank}</span>
                {smallImage(i) ? (
                  <img src={smallImage(i)!} alt="" width={48} height={48} loading="lazy" className={`size-12 flex-none object-cover ${round}`} />
                ) : (
                  <span aria-hidden="true" className={`size-12 flex-none bg-barra-previa ${round}`} />
                )}
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[15px] font-semibold">{i.name}</span>
                  <span className="block truncate text-[13px] text-tinta-2">{playsText(i)}</span>
                </span>
                <Movement item={i} />
              </li>
            ))}
          </ol>
        </>
      )}
    </div>
  );
}

export async function TopsPreview({ period, anchor, topsHref }: { period: PeriodKey; anchor: string; topsHref: string }) {
  // Las tres listas a la vez, no una detrás de otra
  const lists = await Promise.all(COLUMNS.map((c) => getTop(c.entity, period, anchor, 5)));
  return (
    <section aria-labelledby="tops-h" className="flex flex-col gap-[22px]">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h2 id="tops-h" className="font-display text-[28px] font-semibold tracking-[-0.04em] md:text-[40px]">Lo más escuchado</h2>
        <Link href={topsHref} className="flex min-h-11 items-center text-sm font-bold no-underline">
          Ver todos los tops →
        </Link>
      </div>
      <div className="grid gap-7 md:grid-cols-[repeat(auto-fit,minmax(300px,1fr))]">
        {COLUMNS.map((c, idx) => (
          <Column key={c.entity} entity={c.entity} title={c.title} items={lists[idx]} />
        ))}
      </div>
    </section>
  );
}

export function TopsPreviewSkeleton() {
  return (
    <Loading label="lo más escuchado">
      <div className="flex flex-col gap-[22px]">
        <Bone className="h-10 w-72" />
        <div className="grid gap-7 md:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <div key={i} className="flex flex-col gap-3.5">
              <Bone className="h-3 w-20" />
              <Bone className="h-[230px] w-full rounded-destacada" />
              <Bone className="h-6 w-40" />
              {[0, 1, 2, 3].map((j) => <Bone key={j} className="h-12 w-full" />)}
            </div>
          ))}
        </div>
      </div>
    </Loading>
  );
}
