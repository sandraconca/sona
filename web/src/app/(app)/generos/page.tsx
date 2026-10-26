// 04 Géneros: tu mezcla de géneros del periodo (semana, mes, año o siempre),
// la ficha de un género, el río desde 2017 con tus eras, tu día en géneros y
// tus microgéneros. URL: /generos?p=mes&d=2026-10-22&g=electronica&rio=pct
// (ver lib/generos.ts).
//
// Como en el resto de pantallas, cada bloque pide sus datos dentro de su
// propio <Suspense>: las consultas van en paralelo.
import type { Metadata } from "next";
import { Suspense } from "react";

import { Ambient } from "@/components/ambient";
import { DayGenres, DayMicroSkeleton, Microgenres } from "@/components/generos/day-micro";
import { GenreKpis, GenreKpisSkeleton } from "@/components/generos/genre-kpis";
import { MixAndDetail, MixAndDetailSkeleton } from "@/components/generos/mix-detail";
import { River, RiverSkeleton } from "@/components/generos/river";
import { PeriodHeader } from "@/components/period-header";
import { Bone } from "@/components/skeleton";
import { getGenreOverview, getHistoryTotals, getToday } from "@/lib/data";
import { GENRE_PERIODS, genreHeadline, genreTitle, parseGenreParams, topGroup } from "@/lib/generos";
import { madridToday, parsePeriodParams, periodTitle, prevPeriodLabel, shiftPeriod, slugOf } from "@/lib/period";
import type { GenrePeriod } from "@/lib/types";
import { longDate } from "@/lib/viaje";

export const metadata: Metadata = { title: "Géneros" };

type SearchParams = Promise<{ p?: string; d?: string; g?: string; rio?: string }>;

export default function GenerosPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <Suspense fallback={<GenerosSkeleton />}>
      <Generos searchParams={searchParams} />
    </Suspense>
  );
}

async function Generos({ searchParams }: { searchParams: SearchParams }) {
  const sp = await searchParams;
  const today = await getToday();
  const { all, slug, group: asked, river } = parseGenreParams(sp.p, sp.g, sp.rio);
  // En «Siempre» no hay periodo: la cabecera usa el mes en curso solo para sus enlaces
  const { period, anchor } = parsePeriodParams(slug, all ? undefined : sp.d, today);
  const gPeriod: GenrePeriod = all ? "all" : period;

  // Las mismas consultas que los bloques y que Viaje: salen de la caché
  const [o, history] = await Promise.all([getGenreOverview(gPeriod, anchor), getHistoryTotals()]);
  const selected = asked ?? topGroup(o.mix_cur) ?? "indie";
  const since = madridToday(new Date(history.first_played));   // tu primera escucha (fecha de Madrid)
  const firstYear = Number(since.slice(0, 4));

  const title = all ? genreTitle(null) : genreTitle(periodTitle(period, anchor, today));
  const periodLabel = all ? "de siempre" : title.replace(/^Géneros /, "");
  const prevAnchor = all ? null : shiftPeriod(period, anchor, -1, today);
  const curLabel = all ? "Siempre" : periodTitle(period, anchor, today);
  const prevTitle = prevAnchor ? periodTitle(period, prevAnchor, today) : null;
  const prevLabel = all ? null : prevPeriodLabel(period, anchor, today);

  // Parámetros propios de la página que se conservan al cambiar de periodo
  const extra: Record<string, string> = {};
  if (asked) extra.g = asked;
  if (river === "pct") extra.rio = "pct";
  const hrefWith = (changes: Record<string, string | null>) => {
    const qs = new URLSearchParams({ p: all ? "siempre" : slugOf(period) });
    if (!all && anchor !== today) qs.set("d", anchor);
    const merged: Record<string, string | null> = { ...extra, ...changes };
    for (const [k, v] of Object.entries(merged)) if (v) qs.set(k, v);
    return `/generos?${qs}`;
  };
  const allHref = `/generos?${new URLSearchParams({ p: "siempre", ...extra })}`;

  // Color ambiental: la foto real del primero de sus 3 artistas que la tenga.
  // Un artista sin foto trae la portada de su álbum más escuchado (has_photo
  // = false): esa no vale. Si ninguno tiene foto, no hay color ambiental.
  const ambientSrc = o.groups.find((g) => g.group === selected)?.artists.find((a) => a.has_photo)?.image ?? null;

  return (
    <>
      <Suspense fallback={null}>
        <Ambient src={ambientSrc} />
      </Suspense>

      <PeriodHeader
        period={period}
        anchor={anchor}
        today={today}
        basePath="/generos"
        periods={GENRE_PERIODS}
        title={title}
        extra={extra}
        subtitle={genreHeadline(o.mix_cur, o.mix_prev, all ? firstYear : null)}
        allTime={{ href: allHref, active: all, range: `Desde el ${longDate(since)}` }}
      />

      <Suspense fallback={<GenreKpisSkeleton />}>
        <GenreKpis period={gPeriod} anchor={anchor} prevLabel={prevLabel} />
      </Suspense>

      <Suspense fallback={<MixAndDetailSkeleton />}>
        <MixAndDetail
          period={gPeriod}
          anchor={anchor}
          selected={selected}
          curLabel={curLabel}
          prevLabel={prevTitle}
          periodLabel={periodLabel}
          firstYear={firstYear}
          hrefWith={hrefWith}
        />
      </Suspense>

      <Suspense fallback={<RiverSkeleton />}>
        <River today={today} mode={river} selected={selected} hrefWith={hrefWith} />
      </Suspense>

      <Suspense fallback={<DayMicroSkeleton />}>
        <div className="flex flex-wrap items-stretch gap-3 md:gap-4">
          <DayGenres period={gPeriod} anchor={anchor} selected={selected} periodLabel={periodLabel} />
          <Microgenres period={gPeriod} anchor={anchor} hasPrev={!all} prevLabel={prevTitle?.toLowerCase() ?? null} />
        </div>
      </Suspense>

      <p className="text-xs leading-normal text-texto-2">
        Cada artista cuenta en un solo macrogénero (el principal), y los 12 macrogéneros se agrupan en 7 colores.
        Variedad = índice de Shannon sobre los 12 macrogéneros, de 0 a 100, sin contar los artistas sin género; se
        compara con tus periodos de 100 escuchas o más. Microgéneros = las 3 etiquetas principales de Last.fm de cada
        artista, sin las genéricas («pop», «indie», «rock»…). Mejor momento = trimestre con 300 escuchas o más.
      </p>
    </>
  );
}

function GenerosSkeleton() {
  return (
    <>
      <div className="flex flex-col gap-2">
        <Bone className="h-3 w-48" />
        <Bone className="h-9 w-80 md:h-10" />
      </div>
      <GenreKpisSkeleton />
    </>
  );
}
