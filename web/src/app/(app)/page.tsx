// 01 Resumen. La URL decide el periodo: /?p=semana&d=2026-10-22.
//
// Estructura pensada para la velocidad:
//  * La página en sí no espera a nada: el armazón (cabecera, navegación) sale
//    al instante.
//  * Cada sección pide sus datos dentro de su propio <Suspense>, así que las
//    consultas van EN PARALELO y cada sección aparece en cuanto tiene los suyos,
//    con un esqueleto de carga mientras tanto.
import type { Metadata } from "next";
import { Suspense } from "react";

import { getToday } from "@/lib/data";
import { PeriodHeader } from "@/components/period-header";
import { ResumenAmbient } from "@/components/resumen/ambient";
import { Bone } from "@/components/skeleton";
import { DailyBars, DailyBarsSkeleton } from "@/components/resumen/daily-bars";
import { Kpis, KpisSkeleton } from "@/components/resumen/kpis";
import { ObsessionPanel, ObsessionSkeleton } from "@/components/resumen/obsession";
import { PeriodSongPanel } from "@/components/resumen/period-song";
import { TopsPreview, TopsPreviewSkeleton } from "@/components/resumen/tops-preview";
import { YearCalendar, YearCalendarSkeleton } from "@/components/resumen/year-calendar";
import { parsePeriodParams, periodEnd, slugOf } from "@/lib/period";

export const metadata: Metadata = { title: "Resumen" };

type SearchParams = Promise<{ p?: string; d?: string }>;

export default function ResumenPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <Suspense fallback={<ResumenSkeleton />}>
      <Resumen searchParams={searchParams} />
    </Suspense>
  );
}

async function Resumen({ searchParams }: { searchParams: SearchParams }) {
  const { p, d } = await searchParams;
  // "Hoy" sale de una caché de pocos minutos (ver getToday): así la página
  // se puede precargar desde la barra y volver a ella es instantáneo.
  const today = await getToday();
  const { period, anchor } = parsePeriodParams(p, d, today);
  // Día y Semana: la obsesión mira los 7 días que terminan en el último día del
  // periodo (o hoy). Mes y Año: la canción del periodo (nº 1 de Tops → Canciones).
  const end = periodEnd(period, anchor);
  const obsessionAnchor = end < today ? end : today;
  const songPeriod = period === "month" || period === "year" ? period : null;
  // Vista Año de un año ya cerrado: el calendario muestra ese año entero
  const closedYear = period === "year" && end < today ? Number(anchor.slice(0, 4)) : null;
  const topsHref = `/tops?p=${slugOf(period)}${anchor !== today ? `&d=${anchor}` : ""}`;

  return (
    <>
      {/* Degradado tenue con los tonos de la portada de la obsesión (detrás de todo) */}
      <Suspense fallback={null}>
        <ResumenAmbient anchor={obsessionAnchor} songPeriod={songPeriod} periodAnchor={anchor} />
      </Suspense>

      <PeriodHeader period={period} anchor={anchor} today={today} basePath="/" />

      <Suspense fallback={<KpisSkeleton />}>
        <Kpis period={period} anchor={anchor} today={today} />
      </Suspense>

      <Suspense fallback={<ObsessionSkeleton />}>
        {songPeriod ? <PeriodSongPanel period={songPeriod} anchor={anchor} /> : <ObsessionPanel anchor={obsessionAnchor} />}
      </Suspense>

      <Suspense fallback={<DailyBarsSkeleton />}>
        <DailyBars period={period} anchor={anchor} today={today} />
      </Suspense>

      <Suspense fallback={<TopsPreviewSkeleton />}>
        <TopsPreview period={period} anchor={anchor} topsHref={topsHref} />
      </Suspense>

      <Suspense fallback={<YearCalendarSkeleton />}>
        <YearCalendar today={today} year={closedYear} />
      </Suspense>
    </>
  );
}

function ResumenSkeleton() {
  return (
    <>
      <div className="flex flex-col gap-2">
        <Bone className="h-3 w-48" />
        <Bone className="h-9 w-64 md:h-10" />
      </div>
      <KpisSkeleton />
    </>
  );
}
