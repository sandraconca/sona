// 02 Tops. La URL decide qué se ve:
//   /tops?p=semana&d=2026-10-22&e=canciones&v=mosaico&n=50
// (periodo, tipo de ranking, vista y cuántos puestos; ver lib/tops.ts).
//
// Igual que en el Resumen, cada bloque pide sus datos dentro de su propio
// <Suspense>: las consultas van en paralelo y cada bloque aparece en cuanto
// tiene lo suyo.
import type { Metadata } from "next";
import { Suspense } from "react";

import { Ambient } from "@/components/ambient";
import { PeriodHeader } from "@/components/period-header";
import { Bone } from "@/components/skeleton";
import { TopsControls, TopsControlsSkeleton } from "@/components/tops/tops-controls";
import { TopsInsights, TopsInsightsSkeleton } from "@/components/tops/tops-insights";
import { TopsRanking, TopsRankingSkeleton, fetchLimit } from "@/components/tops/tops-ranking";
import { getToday, getTop } from "@/lib/data";
import { parsePeriodParams, slugOf } from "@/lib/period";
import { entitySlug, parseTopsParams } from "@/lib/tops";
import type { PeriodKey, TopEntity } from "@/lib/types";

export const metadata: Metadata = { title: "Tops" };

type SearchParams = Promise<{ p?: string; d?: string; e?: string; v?: string; n?: string }>;

export default function TopsPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <Suspense fallback={<TopsSkeleton />}>
      <Tops searchParams={searchParams} />
    </Suspense>
  );
}

/** Degradado ambiental con los tonos de la imagen del nº 1. */
async function TopsAmbient({ entity, period, anchor, limit }: { entity: TopEntity; period: PeriodKey; anchor: string; limit: number }) {
  // Misma consulta que el ranking (mismos argumentos): la caché la reutiliza
  const [first] = await getTop(entity, period, anchor, fetchLimit(limit));
  return <Ambient src={first?.image_md ?? first?.image_url} />;
}

async function Tops({ searchParams }: { searchParams: SearchParams }) {
  const { p, d, e, v, n } = await searchParams;
  // "Hoy" sale de una caché de pocos minutos (ver getToday): así la página
  // se puede precargar desde la barra y volver a ella es instantáneo.
  const today = await getToday();
  const { period, anchor } = parsePeriodParams(p, d, today);
  const { entity, view, limit } = parseTopsParams(e, v, n);

  // Opciones de la página que se conservan al cambiar de periodo…
  const extra: Record<string, string> = {};
  if (entity !== "artist") extra.e = entitySlug(entity);
  if (view !== "lista") extra.v = view;
  // …y enlaces que cambian una opción y conservan el resto
  const hrefWith = (changes: Record<string, string | null>) => {
    const qs = new URLSearchParams({ p: slugOf(period) });
    if (anchor !== today) qs.set("d", anchor);
    const all: Record<string, string | null> = { ...extra, ...(limit === 50 ? { n: "50" } : {}), ...changes };
    for (const [k, val] of Object.entries(all)) if (val !== null) qs.set(k, val);
    return `/tops?${qs}`;
  };

  return (
    <>
      <Suspense fallback={null}>
        <TopsAmbient entity={entity} period={period} anchor={anchor} limit={limit} />
      </Suspense>

      <PeriodHeader period={period} anchor={anchor} today={today} basePath="/tops" eyebrow="Tops" extra={extra} />

      <Suspense fallback={<TopsControlsSkeleton />}>
        <TopsControls period={period} anchor={anchor} entity={entity} view={view} hrefWith={hrefWith} />
      </Suspense>

      <Suspense fallback={<TopsInsightsSkeleton />}>
        <TopsInsights entity={entity} period={period} anchor={anchor} />
      </Suspense>

      <Suspense fallback={<TopsRankingSkeleton />}>
        <TopsRanking entity={entity} period={period} anchor={anchor} view={view} limit={limit} hrefWith={hrefWith} />
      </Suspense>
    </>
  );
}

function TopsSkeleton() {
  return (
    <>
      <div className="flex flex-col gap-2">
        <Bone className="h-3 w-48" />
        <Bone className="h-9 w-64 md:h-10" />
      </div>
      <TopsControlsSkeleton />
      <TopsRankingSkeleton />
    </>
  );
}
