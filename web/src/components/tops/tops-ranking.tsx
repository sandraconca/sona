// El ranking del periodo.
// * Lista: el nº 1 en un panel protagonista sobre su portada desenfocada,
//   el 2 y el 3 en tarjetas (podio) y del 4 en adelante en una lista con
//   barra proporcional a las escuchas del nº 1.
// * Mosaico: todos en cuadrícula, imagen grande y nombre.
// Debajo, "Ver del 11 al 50" (o volver al top 10), que cambia la URL (n=50).
import Link from "next/link";

import { Artwork } from "@/components/artwork";
import { HeroBackdrop } from "@/components/hero-backdrop";
import { Movement } from "@/components/movement";
import { Bone, Loading } from "@/components/skeleton";
import { TruncText } from "@/components/trunc-text";
import { getTop } from "@/lib/data";
import { fmtInt, movementLabel } from "@/lib/format";
import { largeImage, smallImage } from "@/lib/images";
import { monthYearLong } from "@/lib/period";
import { sparkValues, type TopsView } from "@/lib/tops";
import type { PeriodKey, TopEntity, TopItem } from "@/lib/types";

/** Cuántos se piden: uno más de los que se enseñan, para saber si hay más. */
export function fetchLimit(limit: number) {
  return limit === 10 ? 11 : 50;
}

function subOf(entity: TopEntity, i: TopItem): string | null {
  if (entity === "artist") return i.macro && i.macro !== "Sin género" ? i.macro : null;
  if (entity === "track" && i.album_name && i.album_name !== i.name) return `${i.subtitle} · ${i.album_name}`;
  return i.subtitle;
}

const altOf = (entity: TopEntity, i: TopItem) => (entity === "artist" ? `Foto de ${i.name}` : `Portada de ${i.name}`);

// ---------------------------------------------------------------------
// Nº 1
// ---------------------------------------------------------------------

function First({ entity, period, item }: { entity: TopEntity; period: PeriodKey; item: TopItem }) {
  const spark = sparkValues(period, item.daily);
  const max = Math.max(1, ...spark);
  const peak = spark.indexOf(Math.max(...spark));
  const m = movementLabel(item.movement, item.movement_n);
  const sub = subOf(entity, item);

  return (
    <article
      aria-label={`Número 1: ${item.name}, ${fmtInt(item.plays)} escuchas`}
      className="relative min-w-0 flex-[1.25_1_520px] overflow-hidden rounded-[18px] bg-superficie md:rounded-panel"
    >
      <HeroBackdrop src={item.image_md ?? item.image_url} />
      <div className="relative flex flex-wrap gap-5 p-4 text-heroe-texto md:gap-[26px] md:p-6">
        <div className="relative min-w-0 flex-[1_1_260px]">
          <Artwork
            src={largeImage(item)}
            alt={altOf(entity, item)}
            name={item.name}
            height={340}
            eager
            className="block h-[240px] w-full rounded-destacada shadow-[0_20px_50px_rgba(0,0,0,0.35)] md:h-[340px]"
          />
          <span className="absolute left-3 top-3 rounded-full bg-boton px-3.5 py-1.5 text-sm font-bold text-white">Nº 1</span>
        </div>

        <div className="flex min-w-0 flex-[1_1_220px] flex-col justify-end gap-4">
          <div>
            <TruncText as="h2" text={item.name} lines={2} className="text-[28px] font-extrabold leading-[1.05] tracking-[-0.03em] md:text-[40px]" />
            {sub && <TruncText as="p" text={sub} className="mt-1.5 text-[15px] text-heroe-texto-2" />}
          </div>
          <div className="flex flex-wrap gap-6">
            <div>
              <div className="text-[36px] font-extrabold leading-none tracking-[-0.035em] md:text-[44px]">{fmtInt(item.plays)}</div>
              <div className="mt-1 text-[13px] text-heroe-texto-2">escuchas</div>
            </div>
            <div>
              <div className="text-[36px] font-extrabold leading-none tracking-[-0.035em] md:text-[44px]">{fmtInt(item.minutes)}</div>
              <div className="mt-1 text-[13px] text-heroe-texto-2">minutos</div>
            </div>
          </div>
          <div
            role="img"
            aria-label={`Escuchas de ${item.name} a lo largo del periodo: ${spark.join(", ")}`}
            className="flex h-12 items-end gap-[3px] md:gap-1.5"
          >
            {spark.map((v, i) => (
              <div
                key={i}
                className={`min-w-0 flex-1 rounded ${i === peak && v > 0 ? "bg-spark-on" : "bg-spark-off"}`}
                style={{ height: Math.round((v / max) * 44) + 4 }}
              />
            ))}
          </div>
          <div className="flex justify-between gap-3 border-t border-heroe-texto/15 pt-3 text-[13px] text-heroe-texto-2">
            <span>{item.first_played ? `Primera escucha: ${monthYearLong(item.first_played.slice(0, 10))}` : ""}</span>
            <span title={m.title} className="font-bold text-heroe-texto">
              <span aria-hidden="true">{item.movement === "new" ? "NUEVO" : m.text}</span>
              <span className="sr-only">{m.title}</span>
            </span>
          </div>
        </div>
      </div>
    </article>
  );
}

// ---------------------------------------------------------------------
// Podio (2.º y 3.º)
// ---------------------------------------------------------------------

function Podium({ entity, item }: { entity: TopEntity; item: TopItem }) {
  const sub = subOf(entity, item);
  return (
    <article
      aria-label={`Número ${item.rank}: ${item.name}, ${fmtInt(item.plays)} escuchas`}
      className="flex flex-auto items-center gap-4 rounded-[18px] bg-superficie p-3.5 md:gap-[18px] md:rounded-panel md:p-[18px]"
    >
      <div className="relative flex-none">
        <Artwork
          src={largeImage(item)}
          alt={altOf(entity, item)}
          name={item.name}
          width={150}
          height={150}
          className={`size-24 md:size-[150px] ${entity === "artist" ? "rounded-full" : "rounded-destacada"}`}
        />
        <span className="absolute left-1.5 top-1.5 flex h-8 min-w-8 items-center justify-center rounded-full bg-insignia px-2.5 text-sm font-bold text-white backdrop-blur-md md:left-2 md:top-2">
          {item.rank}
        </span>
      </div>
      <div className="flex min-w-0 flex-auto flex-col gap-2.5">
        <div>
          <TruncText as="h3" text={item.name} lines={2} className="text-lg font-bold leading-[1.1] tracking-[-0.02em] md:text-2xl" />
          {sub && <TruncText as="p" text={sub} className="mt-1 text-[13px] text-texto-2 md:text-sm" />}
        </div>
        <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
          <span>
            <span className="text-2xl font-bold tracking-[-0.03em] md:text-[30px]">{fmtInt(item.plays)}</span>{" "}
            <span className="text-[13px] text-texto-2">escuchas</span>
          </span>
          <span className="text-[13px] text-texto-2">{fmtInt(item.minutes)} min</span>
          <Movement item={item} className="text-[13px]" />
        </div>
      </div>
    </article>
  );
}

// ---------------------------------------------------------------------
// Del 4 en adelante
// ---------------------------------------------------------------------

function Rest({ entity, items, top }: { entity: TopEntity; items: TopItem[]; top: number }) {
  return (
    <section aria-label={`Del ${items[0].rank} al ${items[items.length - 1].rank}`} className="rounded-[18px] bg-superficie px-3 py-1 md:rounded-panel md:px-6 md:py-2">
      <ol start={items[0].rank} className="m-0 list-none p-0">
        {items.map((i) => {
          const sub = subOf(entity, i);
          return (
            <li key={i.key} className="flex items-center gap-2.5 border-b border-divisor py-3 last:border-0 md:gap-[18px]">
              <span className="w-5 flex-none text-right text-lg font-semibold tracking-[-0.03em] text-texto-2 md:w-[34px] md:text-[26px]">{i.rank}</span>
              <Artwork
                src={smallImage(i)}
                alt=""
                name={i.name}
                width={56}
                height={56}
                className={`size-11 flex-none md:size-14 ${entity === "artist" ? "rounded-full" : "rounded-miniatura"}`}
              />
              <span className="flex min-w-0 flex-1 flex-col gap-0.5 md:flex-[0_1_300px]">
                <TruncText text={i.name} className="text-[15px] font-bold md:text-base" />
                {sub && <TruncText text={sub} className="text-[13px] text-texto-2" />}
              </span>
              {/* Barra proporcional a las escuchas del nº 1 (decorativa: la cifra va al lado) */}
              <span aria-hidden="true" className="hidden h-2.5 flex-[1_1_120px] overflow-hidden rounded-full bg-elevado md:block">
                <span className="block h-full rounded-full bg-acento" style={{ width: `${Math.round((i.plays / top) * 100)}%` }} />
              </span>
              <span className="flex-none text-right md:w-[92px]">
                <span className="text-[15px] font-bold tracking-[-0.02em] md:text-[22px]">{fmtInt(i.plays)}</span>{" "}
                <span className="text-xs text-texto-2">esc.</span>
              </span>
              <span className="hidden w-[70px] flex-none text-right text-[13px] text-texto-2 md:block">{fmtInt(i.minutes)} min</span>
              <span className="flex w-11 flex-none justify-end md:w-[68px]">
                <Movement item={i} className="text-[13px]" />
              </span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

// ---------------------------------------------------------------------
// Mosaico
// ---------------------------------------------------------------------

function Mosaic({ entity, items }: { entity: TopEntity; items: TopItem[] }) {
  return (
    <ol aria-label={`Mosaico del top ${items.length}`} className="m-0 grid list-none grid-cols-2 gap-x-3 gap-y-5 p-0 md:grid-cols-[repeat(auto-fill,minmax(200px,1fr))] md:gap-x-5 md:gap-y-7">
      {items.map((i) => (
        <li key={i.key} className="flex min-w-0 flex-col gap-2.5">
          <div className="relative">
            <Artwork
              src={largeImage(i)}
              alt={altOf(entity, i)}
              name={i.name}
              height={200}
              className={`block aspect-square w-full ${entity === "artist" ? "rounded-full" : "rounded-destacada"}`}
            />
            <span className="absolute left-2.5 top-2.5 flex h-8 min-w-8 items-center justify-center rounded-full bg-insignia px-2.5 text-sm font-bold text-white backdrop-blur-md">
              {i.rank}
            </span>
          </div>
          <div className="flex items-start justify-between gap-2">
            <span className="flex min-w-0 flex-col">
              <TruncText text={i.name} className="text-[15px] font-bold tracking-[-0.01em] md:text-lg" />
              <span className="text-[13px] text-texto-2">{fmtInt(i.plays)} escuchas</span>
            </span>
            <Movement item={i} className="mt-1 text-xs" />
          </div>
        </li>
      ))}
    </ol>
  );
}

// ---------------------------------------------------------------------

export async function TopsRanking({ entity, period, anchor, view, limit, hrefWith }: {
  entity: TopEntity;
  period: PeriodKey;
  anchor: string;
  view: TopsView;
  limit: number;
  hrefWith: (changes: Record<string, string | null>) => string;
}) {
  const all = await getTop(entity, period, anchor, fetchLimit(limit));
  const items = all.slice(0, limit);
  const hasMore = limit === 10 && all.length > 10;

  if (!items.length) {
    return <p className="rounded-panel bg-superficie p-6 text-[15px] text-texto-2">Sin escuchas en este periodo.</p>;
  }

  const [first, ...others] = items;
  return (
    <div className="flex flex-col gap-4 md:gap-7">
      {view === "mosaico" ? (
        <Mosaic entity={entity} items={items} />
      ) : (
        <>
          <div className="flex flex-wrap gap-3 md:gap-5">
            <First entity={entity} period={period} item={first} />
            {others.length > 0 && (
              <div className="flex min-w-0 flex-[1_1_380px] flex-col gap-3 md:gap-5">
                {others.slice(0, 2).map((i) => <Podium key={i.key} entity={entity} item={i} />)}
              </div>
            )}
          </div>
          {others.length > 2 && <Rest entity={entity} items={others.slice(2)} top={first.plays} />}
        </>
      )}

      {(hasMore || limit === 50) && (
        <div className="flex justify-center">
          <Link
            href={hrefWith({ n: limit === 10 ? "50" : null })}
            scroll={limit !== 10}
            className="flex min-h-11 items-center gap-2 rounded-full bg-elevado px-6 text-sm font-semibold text-texto no-underline"
          >
            {limit === 10 ? "Ver del 11 al 50" : "Ver solo el top 10"}
            <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true" className={limit === 10 ? "" : "rotate-180"}>
              <path d="M4 6 L8 10 L12 6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </Link>
        </div>
      )}
    </div>
  );
}

export function TopsRankingSkeleton() {
  return (
    <Loading label="el ranking">
      <div className="flex flex-col gap-4 md:gap-7">
        <div className="flex flex-wrap gap-3 md:gap-5">
          <Bone className="h-[420px] min-w-0 flex-[1.25_1_520px] rounded-panel md:h-[388px]" />
          <div className="flex min-w-0 flex-[1_1_380px] flex-col gap-3 md:gap-5">
            <Bone className="h-[124px] rounded-panel md:h-[184px]" />
            <Bone className="h-[124px] rounded-panel md:h-[184px]" />
          </div>
        </div>
        <Bone className="h-[400px] rounded-panel" />
      </div>
    </Loading>
  );
}
