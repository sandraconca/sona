// 06 Descubrir: artistas nuevos del periodo, el ritmo con que descubres,
// cuántos se quedan, los que te echan de menos, los reencuentros y tus joyas
// ocultas. URL: /descubrir?p=mes&d=2026-10-22&o=recientes (ver lib/discover.ts).
//
// Como en el resto de pantallas, cada bloque pide sus datos dentro de su
// propio <Suspense>: las consultas van en paralelo.
import type { Metadata } from "next";
import { Suspense } from "react";

import { Ambient } from "@/components/ambient";
import { DiscoverKpis, DiscoverKpisSkeleton } from "@/components/descubrir/discover-kpis";
import { Gems, GemsSkeleton } from "@/components/descubrir/gems";
import { NewArtists, NewArtistsSkeleton } from "@/components/descubrir/new-artists";
import { Missed, Returned, ReunionsSkeleton } from "@/components/descubrir/reunions";
import { Cohort, Rhythm, RhythmCohortSkeleton } from "@/components/descubrir/rhythm-cohort";
import { PeriodHeader } from "@/components/period-header";
import { Bone } from "@/components/skeleton";
import { getDiscoveries, getToday } from "@/lib/data";
import { DISCOVER_PERIODS, discoverPeriodSlug, discoverTitle, parseSort } from "@/lib/discover";
import { parsePeriodParams, periodTitle, slugOf } from "@/lib/period";
import type { PeriodKey } from "@/lib/types";

export const metadata: Metadata = { title: "Descubrir" };

type SearchParams = Promise<{ p?: string; d?: string; o?: string }>;

export default function DescubrirPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <Suspense fallback={<DescubrirSkeleton />}>
      <Descubrir searchParams={searchParams} />
    </Suspense>
  );
}

/** Degradado ambiental con los tonos de la imagen del primer descubrimiento. */
async function DiscoverAmbient({ period, anchor, sort }: { period: PeriodKey; anchor: string; sort: "plays" | "recent" }) {
  const [first] = await getDiscoveries(period, anchor, sort);   // misma consulta que la lista: caché
  return <Ambient src={first?.image} />;
}

async function Descubrir({ searchParams }: { searchParams: SearchParams }) {
  const { p, d, o } = await searchParams;
  const today = await getToday();
  // Aquí no hay "día": semana, mes (por defecto) o año
  const { period, anchor } = parsePeriodParams(discoverPeriodSlug(p), d, today);
  const sort = parseSort(o);
  const title = periodTitle(period, anchor, today);
  const label = title.charAt(0).toLowerCase() + title.slice(1);           // "octubre", "esta semana", "2026"
  const extra: Record<string, string> = sort === "recent" ? { o: "recientes" } : {};

  const hrefWith = (changes: Record<string, string | null>) => {
    const qs = new URLSearchParams({ p: slugOf(period) });
    if (anchor !== today) qs.set("d", anchor);
    const all: Record<string, string | null> = { ...extra, ...changes };
    for (const [k, v] of Object.entries(all)) if (v) qs.set(k, v);
    return `/descubrir?${qs}`;
  };

  return (
    <>
      <Suspense fallback={null}>
        <DiscoverAmbient period={period} anchor={anchor} sort={sort} />
      </Suspense>

      <PeriodHeader
        period={period}
        anchor={anchor}
        today={today}
        basePath="/descubrir"
        periods={DISCOVER_PERIODS}
        title={discoverTitle(title)}
        extra={extra}
      />

      <Suspense fallback={<DiscoverKpisSkeleton />}>
        <DiscoverKpis period={period} anchor={anchor} today={today} />
      </Suspense>

      <Suspense fallback={<NewArtistsSkeleton />}>
        <NewArtists period={period} anchor={anchor} label={label} sort={sort} hrefWith={hrefWith} />
      </Suspense>

      <Suspense fallback={<RhythmCohortSkeleton />}>
        <div className="flex flex-wrap gap-3 md:gap-4">
          <Rhythm anchor={anchor} today={today} />
          <Cohort year={Number(anchor.slice(0, 4)) - 1} />
        </div>
      </Suspense>

      <Suspense fallback={<ReunionsSkeleton />}>
        <div className="flex flex-wrap gap-3 md:gap-4">
          <Missed today={today} />
          <Returned period={period} anchor={anchor} label={label} />
        </div>
      </Suspense>

      <Suspense fallback={<GemsSkeleton />}>
        <Gems period={period} anchor={anchor} label={label} />
      </Suspense>

      <p className="text-xs leading-normal text-texto-2">
        Descubrimiento = primera escucha histórica de un artista (sin contar julio–diciembre de 2017, cuando empiezan tus
        datos de Last.fm). Enganche = escuchado en 3 días distintos o más. «Llegó por» solo existe desde el 24/10/2026
        (reproducciones recientes de Spotify). Índice mainstream: oyentes de Last.fm en escala logarítmica, de 1.000 (0) a
        10 millones (100).
      </p>
    </>
  );
}

function DescubrirSkeleton() {
  return (
    <>
      <div className="flex flex-col gap-2">
        <Bone className="h-3 w-48" />
        <Bone className="h-9 w-80 md:h-10" />
      </div>
      <DiscoverKpisSkeleton />
    </>
  );
}
