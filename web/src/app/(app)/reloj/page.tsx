// 03 Reloj: ¿cuándo escuchas? Últimos 90 días, en hora de Madrid.
// La URL decide el tipo de día: /reloj?f=laborables (todos | laborables | finde).
//
// Como en el resto de pantallas, cada bloque pide sus datos dentro de su
// propio <Suspense>: las consultas van en paralelo.
import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { ClockPanels, ClockPanelsSkeleton } from "@/components/reloj/clock-panels";
import { Franjas, FranjasSkeleton } from "@/components/reloj/franjas";
import { Bone } from "@/components/skeleton";
import { FILTERS, WINDOW_DAYS, parseFilter, type DayFilter } from "@/lib/clock";
import { getToday } from "@/lib/data";

export const metadata: Metadata = { title: "Reloj" };

type SearchParams = Promise<{ f?: string }>;

export default function RelojPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <Suspense fallback={<RelojSkeleton />}>
      <Reloj searchParams={searchParams} />
    </Suspense>
  );
}

function FilterControl({ filter }: { filter: DayFilter }) {
  return (
    <div role="group" aria-label="Tipo de día" className="flex w-full rounded-full bg-elevado p-[3px] md:w-auto">
      {FILTERS.map((f) => {
        const active = f.key === filter;
        return (
          <Link
            key={f.key}
            href={f.key === "todos" ? "/reloj" : `/reloj?f=${f.key}`}
            aria-current={active ? "true" : undefined}
            className={`flex min-h-[38px] flex-1 items-center justify-center whitespace-nowrap rounded-full px-3 text-[13px] no-underline md:px-5 md:text-sm ${
              active
                ? "bg-segmento-activo font-semibold text-texto shadow-[var(--segmento-sombra)]"
                : "font-medium text-texto-2 hover:text-texto"
            }`}
          >
            {f.label}
          </Link>
        );
      })}
    </div>
  );
}

async function Reloj({ searchParams }: { searchParams: SearchParams }) {
  const { f } = await searchParams;
  // "Hoy" sale de una caché de pocos minutos (ver getToday): así la página
  // se puede precargar desde la barra y volver a ella es instantáneo.
  const today = await getToday();
  const filter = parseFilter(f);

  return (
    <>
      <section aria-label="Filtro" className="flex flex-wrap items-end justify-between gap-4 md:gap-5">
        <div>
          <p className="mb-1 text-[13px] font-medium text-texto-2 md:mb-1.5 md:text-sm">
            Últimos {WINDOW_DAYS} días · hora de Madrid
          </p>
          <h1 className="text-[30px] font-bold leading-[1.1] tracking-[-0.025em] md:text-4xl">¿Cuándo escuchas?</h1>
        </div>
        <FilterControl filter={filter} />
      </section>

      <Suspense fallback={<ClockPanelsSkeleton />}>
        <ClockPanels today={today} filter={filter} />
      </Suspense>

      <Suspense fallback={<FranjasSkeleton />}>
        <Franjas today={today} filter={filter} />
      </Suspense>
    </>
  );
}

function RelojSkeleton() {
  return (
    <>
      <div className="flex flex-col gap-2">
        <Bone className="h-3 w-48" />
        <Bone className="h-9 w-64 md:h-10" />
      </div>
      <ClockPanelsSkeleton />
    </>
  );
}
