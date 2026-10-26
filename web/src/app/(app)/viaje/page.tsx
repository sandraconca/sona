// 07 Viaje en el tiempo: tu historial entero, lo que sonaba tal día como hoy
// en cada año, la ficha de un año, tus eras, de qué año es tu música y tus
// hitos. URL: /viaje?ventana=semana&ano=2019&edad=2019 (ver lib/viaje.ts).
//
// Como en el resto de pantallas, cada bloque pide sus datos dentro de su
// propio <Suspense>: las consultas van en paralelo.
import type { Metadata } from "next";
import { Suspense } from "react";

import { Ambient } from "@/components/ambient";
import { Eras, ErasSkeleton } from "@/components/viaje/eras";
import { HistoryHeader, HistoryHeaderSkeleton } from "@/components/viaje/history-header";
import { Milestones, MilestonesSkeleton } from "@/components/viaje/milestones";
import { MusicAge, MusicAgeSkeleton } from "@/components/viaje/music-age";
import { OnThisDay, OnThisDaySkeleton } from "@/components/viaje/on-this-day";
import { YearSection, YearSectionSkeleton } from "@/components/viaje/year-card";
import { getToday, getYearsOverview } from "@/lib/data";
import { parseViajeParams } from "@/lib/viaje";

export const metadata: Metadata = { title: "Viaje en el tiempo" };

type SearchParams = Promise<{ ventana?: string; ano?: string; edad?: string }>;

export default function ViajePage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <Suspense fallback={<ViajeSkeleton />}>
      <Viaje searchParams={searchParams} />
    </Suspense>
  );
}

async function Viaje({ searchParams }: { searchParams: SearchParams }) {
  const params = await searchParams;
  const today = await getToday();
  // La lista de años hace falta para validar ?ano= (la misma consulta que la ficha: caché)
  const years = await getYearsOverview(today);
  const { scope, year, ageYear, current } = parseViajeParams(params, years.map((y) => y.year), today);
  const picked = years.find((y) => y.year === year);

  const hrefWith = (changes: Record<string, string | null>) => {
    const qs = new URLSearchParams();
    const all: Record<string, string | null> = {
      ventana: scope === "dia" ? null : scope,
      ano: year === current - 1 ? null : String(year),
      edad: ageYear === current ? null : String(ageYear),
      ...changes,
    };
    for (const [k, v] of Object.entries(all)) if (v) qs.set(k, v);
    const s = qs.toString();
    return s ? `/viaje?${s}` : "/viaje";
  };

  return (
    <>
      {/* Color ambiental: los tonos de la portada del álbum nº 1 del año elegido */}
      <Suspense fallback={null}>
        <Ambient src={picked?.top_album?.cover ?? picked?.top_track.cover} />
      </Suspense>

      <Suspense fallback={<HistoryHeaderSkeleton />}>
        <HistoryHeader today={today} />
      </Suspense>

      <Suspense fallback={<OnThisDaySkeleton />}>
        <OnThisDay scope={scope} today={today} hrefWith={hrefWith} />
      </Suspense>

      <Suspense fallback={<YearSectionSkeleton />}>
        <YearSection year={year} today={today} hrefWith={hrefWith} />
      </Suspense>

      <Suspense fallback={<ErasSkeleton />}>
        <Eras today={today} />
      </Suspense>

      <div className="flex flex-wrap items-stretch gap-3 md:gap-4">
        <Suspense fallback={<MusicAgeSkeleton />}>
          <MusicAge ageYear={ageYear} current={current} picked={year} hrefWith={hrefWith} />
        </Suspense>
        <Suspense fallback={<MilestonesSkeleton />}>
          <Milestones />
        </Suspense>
      </div>

      <p className="text-xs leading-normal text-texto-2">
        Años de lanzamiento según el álbum en Spotify (la edición más antigua; los recopilatorios pueden retrasar la
        fecha). Eras calculadas por semestre con el grupo de géneros y el artista nº 1. «Siguen sonando» = 10 escuchas o
        más en lo que va de año (en el año en curso, 5 o más en los últimos 90 días). Descubrimientos desde 2018.
      </p>
    </>
  );
}

function ViajeSkeleton() {
  return (
    <>
      <HistoryHeaderSkeleton />
      <OnThisDaySkeleton />
    </>
  );
}
