// "Lo más escuchado": artistas, álbumes y canciones del periodo, cada uno en
// su panel. El nº 1 con imagen grande; del 2 al 5 en lista con miniatura y
// su movimiento (símbolo + texto, nunca solo color).
import Link from "next/link";

import { Artwork } from "@/components/artwork";
import { Bone, Loading } from "@/components/skeleton";
import { TruncText } from "@/components/trunc-text";
import { getTop } from "@/lib/data";
import { fmtInt, movementLabel } from "@/lib/format";
import { largeImage, smallImage } from "@/lib/images";
import type { PeriodKey, TopEntity, TopItem } from "@/lib/types";

const COLUMNS: { entity: TopEntity; title: string }[] = [
  { entity: "artist", title: "Artistas" },
  { entity: "album", title: "Álbumes" },
  { entity: "track", title: "Canciones" },
];

const PANEL = "flex min-w-0 flex-col gap-3 rounded-[18px] bg-superficie px-4 pb-1.5 pt-4 md:rounded-panel";

function Movement({ item }: { item: TopItem }) {
  const m = movementLabel(item.movement, item.movement_n);
  const isNew = item.movement === "new";
  return (
    <span title={m.title} className={`flex-none text-xs font-semibold ${isNew ? "text-acento-texto" : "text-texto-2"}`}>
      <span aria-hidden="true">{isNew ? "NUEVO" : m.text}</span>
      <span className="sr-only">{m.title}</span>
    </span>
  );
}

function alt(entity: TopEntity, item: TopItem) {
  return entity === "artist" ? `Foto de ${item.name}` : `Portada de ${item.name}`;
}

/** Bajo el nombre del nº 1: el artista (álbumes y canciones) o el género (artistas). */
function firstSub(entity: TopEntity, item: TopItem) {
  if (entity !== "artist") return item.subtitle;
  return item.macro && item.macro !== "Sin género" ? item.macro : null;
}

function Column({ entity, title, items }: { entity: TopEntity; title: string; items: TopItem[] }) {
  const [first, ...rest] = items;
  const round = entity === "artist" ? "rounded-full" : "rounded-miniatura";
  const rowSub = (i: TopItem) => `${entity !== "artist" && i.subtitle ? `${i.subtitle} · ` : ""}${fmtInt(i.plays)} escuchas`;
  const sub = first && firstSub(entity, first);

  return (
    <div className={PANEL}>
      <h3 className="px-1 pt-1 text-xs font-semibold uppercase tracking-[0.06em] text-texto-2">{title}</h3>
      {!first ? (
        <p className="px-1 pb-3 text-[15px] text-texto-2">Sin escuchas en este periodo.</p>
      ) : (
        <>
          <div className="relative">
            <Artwork
              src={largeImage(first)}
              alt={alt(entity, first)}
              name={first.name}
              height={240}
              eager
              className="block h-[200px] w-full rounded-destacada md:h-[240px]"
            />
            <span className="absolute left-3 top-3 flex h-8 min-w-8 items-center justify-center rounded-full bg-insignia px-2.5 text-sm font-bold text-white backdrop-blur-md">
              1<span className="sr-only">º</span>
            </span>
          </div>
          <div className="flex items-start justify-between gap-2.5 px-1">
            <span className="flex min-w-0 flex-col gap-[3px]">
              <TruncText text={first.name} lines={2} className="text-xl font-bold leading-[1.15] tracking-[-0.02em]" />
              {sub && <TruncText text={sub} className="text-[13px] text-texto-2" />}
            </span>
            <span className="flex flex-none flex-col items-end gap-[3px] text-right">
              <span className="text-[15px]">
                <span className="font-bold">{fmtInt(first.plays)}</span> <span className="text-texto-2">escuchas</span>
              </span>
              <Movement item={first} />
            </span>
          </div>
          <ol start={2} className="m-0 list-none px-1">
            {rest.map((i) => (
              <li key={i.key} className="flex items-center gap-3 border-t border-divisor py-[9px]">
                <span className="w-3.5 flex-none text-sm font-semibold text-texto-2">{i.rank}</span>
                <Artwork src={smallImage(i)} alt="" name={i.name} width={46} height={46} className={`size-[46px] flex-none ${round}`} />
                <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <TruncText text={i.name} className="text-[15px] font-semibold" />
                  <TruncText text={rowSub(i)} className="text-[13px] text-texto-2" />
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
    <section aria-labelledby="tops-h" className="flex flex-col gap-2.5 md:gap-[18px]">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h2 id="tops-h" className="text-xl font-bold tracking-[-0.02em] md:text-[28px] md:tracking-[-0.025em]">Lo más escuchado</h2>
        <Link href={topsHref} className="flex min-h-11 items-center gap-1 text-sm font-semibold no-underline">
          Ver todos los tops
          <svg width="12" height="12" viewBox="0 0 16 16" aria-hidden="true">
            <path d="M6 3 L11 8 L6 13" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </Link>
      </div>
      <div className="grid grid-cols-1 gap-2.5 md:grid-cols-[repeat(auto-fit,minmax(300px,1fr))] md:gap-4">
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
      <div className="flex flex-col gap-[18px]">
        <Bone className="h-8 w-60" />
        <div className="grid gap-4 md:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <div key={i} className={`${PANEL} pb-4`}>
              <Bone className="h-3 w-20" />
              <Bone className="h-[200px] w-full rounded-destacada md:h-[240px]" />
              <Bone className="h-6 w-40" />
              {[0, 1, 2, 3].map((j) => <Bone key={j} className="h-11 w-full" />)}
            </div>
          ))}
        </div>
      </div>
    </Loading>
  );
}
