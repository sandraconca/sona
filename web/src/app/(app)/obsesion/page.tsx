// 05 Obsesión: la canción, el artista o el álbum que no te quitas de la
// cabeza (últimos 7 días), cómo va frente a tu obsesión típica, lo que sube
// en el radar, el historial y tus récords.
// URL: /obsesion?k=artista&h=semana (ver lib/obsession.ts).
//
// Como en el resto de pantallas, cada bloque pide sus datos dentro de su
// propio <Suspense>: las consultas van en paralelo.
import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Ambient } from "@/components/ambient";
import { ObsessionCurve, ObsessionCurveSkeleton } from "@/components/obsesion/obsession-curve";
import { ObsessionHero, ObsessionHeroSkeleton } from "@/components/obsesion/obsession-hero";
import { ObsessionHistory, ObsessionHistorySkeleton } from "@/components/obsesion/history";
import { Radar, RadarSkeleton } from "@/components/obsesion/radar";
import { LoopRecords, LoopRecordsSkeleton } from "@/components/obsesion/records";
import { Bone } from "@/components/skeleton";
import { getObsessionDetail, getToday } from "@/lib/data";
import { KINDS, dateRange, kindSlug, parseObsessionParams } from "@/lib/obsession";
import { addDays } from "@/lib/period";
import type { ObsessionEntity } from "@/lib/types";

export const metadata: Metadata = { title: "Obsesión" };

type SearchParams = Promise<{ k?: string; h?: string }>;

export default function ObsesionPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <Suspense fallback={<ObsesionSkeleton />}>
      <Obsesion searchParams={searchParams} />
    </Suspense>
  );
}

/** Degradado ambiental con los tonos de la portada de la obsesión. */
async function ObsessionAmbient({ kind, today }: { kind: ObsessionEntity; today: string }) {
  const o = await getObsessionDetail(kind, today);   // misma consulta que el panel: caché
  return <Ambient src={o?.image_md ?? o?.image} />;
}

async function Obsesion({ searchParams }: { searchParams: SearchParams }) {
  const { k, h } = await searchParams;
  const today = await getToday();
  const { kind, by } = parseObsessionParams(k, h);

  // Enlaces que cambian una opción y conservan la otra
  const hrefWith = (changes: Record<string, string | null>) => {
    const all: Record<string, string | null> = {
      k: kind === "track" ? null : kindSlug(kind),
      h: by === "week" ? "semana" : null,
      ...changes,
    };
    const qs = new URLSearchParams();
    for (const [key, v] of Object.entries(all)) if (v) qs.set(key, v);
    const q = qs.toString();
    return q ? `/obsesion?${q}` : "/obsesion";
  };

  return (
    <>
      <Suspense fallback={null}>
        <ObsessionAmbient kind={kind} today={today} />
      </Suspense>

      <section aria-label="Tipo de obsesión" className="flex flex-wrap items-end justify-between gap-4 md:gap-5">
        <div>
          <p className="mb-1 text-[13px] font-medium text-texto-2 md:mb-1.5 md:text-sm">
            Últimos 7 días · {dateRange(addDays(today, -6), today)}
          </p>
          <h1 className="text-[30px] font-bold leading-[1.1] tracking-[-0.025em] md:text-4xl">Tu obsesión del momento</h1>
        </div>
        <div role="group" aria-label="Qué obsesión ver" className="flex w-full rounded-full bg-elevado p-[3px] md:w-auto">
          {KINDS.map((x) => {
            const on = x.key === kind;
            return (
              <Link
                key={x.key}
                href={hrefWith({ k: x.key === "track" ? null : x.slug })}
                aria-current={on ? "true" : undefined}
                className={`flex min-h-[38px] flex-1 items-center justify-center rounded-full px-[18px] text-[13px] no-underline md:text-sm ${
                  on ? "bg-segmento-activo font-semibold text-texto shadow-[var(--segmento-sombra)]" : "font-medium text-texto-2 hover:text-texto"
                }`}
              >
                {x.label}
              </Link>
            );
          })}
        </div>
      </section>

      <Suspense fallback={<ObsessionHeroSkeleton />}>
        <ObsessionHero kind={kind} today={today} />
      </Suspense>

      <div className="flex flex-wrap gap-3 md:gap-4">
        <Suspense fallback={<ObsessionCurveSkeleton />}>
          <ObsessionCurve kind={kind} today={today} />
        </Suspense>
        <Suspense fallback={<RadarSkeleton />}>
          <Radar today={today} />
        </Suspense>
      </div>

      <Suspense fallback={<ObsessionHistorySkeleton />}>
        <ObsessionHistory kind={kind} by={by} today={today} hrefWith={hrefWith} />
      </Suspense>

      <Suspense fallback={<LoopRecordsSkeleton />}>
        <LoopRecords />
      </Suspense>

      <p className="text-xs leading-normal text-texto-2">
        Obsesión = mayor exceso de escuchas en los últimos 7 días sobre tu media semanal de los 90 anteriores (al menos el
        doble y un mínimo de 5 escuchas para una canción, 8 para un álbum y 10 para un artista). «Sigue sonando» = alguna
        escucha en los últimos 14 días; «Ha vuelto» = volvió a sonar tras 60 días o más sin escucharla.
      </p>
    </>
  );
}

function ObsesionSkeleton() {
  return (
    <>
      <div className="flex flex-col gap-2">
        <Bone className="h-3 w-56" />
        <Bone className="h-9 w-72 md:h-10" />
      </div>
      <ObsessionHeroSkeleton />
    </>
  );
}
