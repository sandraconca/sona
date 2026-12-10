// Cabecera del periodo: rango de fechas, título ("Esta semana"), flechas
// anterior/siguiente y control segmentado Día · Semana · Mes · Año (en
// Géneros, también «Siempre»).
// Todo son enlaces (?p=semana&d=2026-10-22): funciona sin JavaScript, con
// teclado, y cada periodo tiene su propia URL que se puede guardar.
import Link from "next/link";

import {
  PERIODS, periodTitle, rangeLabel, rangeLabelShort, prevNavAnchor, shiftPeriod, slugOf } from "@/lib/period";
import type { PeriodKey } from "@/lib/types";

// extra: otros parámetros de la página que se conservan al cambiar de periodo
// (en Tops, el tipo de ranking y la vista)
function href(basePath: string, period: PeriodKey, anchor: string, today: string, extra: Record<string, string> = {}) {
  const qs = new URLSearchParams({ p: slugOf(period) });
  if (anchor !== today) qs.set("d", anchor);
  for (const [k, v] of Object.entries(extra)) qs.set(k, v);
  return `${basePath}?${qs}`;
}

function Arrow({ dir }: { dir: "prev" | "next" }) {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true">
      <path
        d={dir === "prev" ? "M10 3 L5 8 L10 13" : "M6 3 L11 8 L6 13"}
        fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"
      />
    </svg>
  );
}

const ARROW_CLS = "flex size-11 items-center justify-center rounded-full bg-elevado text-texto";

function Arrows({ prev, next }: { prev: string | null; next: string | null }) {
  return (
    <div className="flex gap-2">
      {prev ? (
        <Link href={prev} aria-label="Periodo anterior" className={ARROW_CLS}><Arrow dir="prev" /></Link>
      ) : (
        <span aria-hidden="true" className={`${ARROW_CLS} opacity-35`}><Arrow dir="prev" /></span>
      )}
      {next ? (
        <Link href={next} aria-label="Periodo siguiente" className={ARROW_CLS}><Arrow dir="next" /></Link>
      ) : (
        // El periodo en curso no tiene "siguiente": flecha apagada
        <span aria-hidden="true" className={`${ARROW_CLS} opacity-35`}><Arrow dir="next" /></span>
      )}
    </div>
  );
}

export function PeriodHeader({ period, anchor, today, basePath, eyebrow, extra, periods, title: customTitle, allTime, subtitle }: {
  period: PeriodKey; anchor: string; today: string; basePath: string; eyebrow?: string; extra?: Record<string, string>;
  periods?: PeriodKey[];   // escalas que se ofrecen (por defecto, las cuatro)
  title?: string;          // título propio ("Descubrimientos de octubre"); por defecto, el del periodo
  // Opción «Siempre» al final del control (Géneros): todo el historial, sin flechas
  allTime?: { href: string; active: boolean; range: string };
  subtitle?: string;       // frase bajo el título
}) {
  const prev = prevNavAnchor(period, anchor, today);
  const next = shiftPeriod(period, anchor, 1, today);
  const prevHref = prev ? href(basePath, period, prev, today, extra) : null;
  const nextHref = next ? href(basePath, period, next, today, extra) : null;
  const title = customTitle ?? periodTitle(period, anchor, today);
  const all = allTime?.active ?? false;

  return (
    <section aria-label="Periodo" className="flex flex-wrap items-end justify-between gap-4 md:gap-5">
      <div className="flex w-full items-end justify-between gap-3 md:w-auto">
        <div className="min-w-0">
          <p className="mb-1 text-[13px] font-medium text-texto-2 md:mb-1.5 md:text-sm">
            {eyebrow && <span>{eyebrow} · </span>}
            {all ? (
              <span>{allTime!.range}</span>
            ) : (
              <>
                <span className="md:hidden">{rangeLabelShort(period, anchor, today)}</span>
                <span className="hidden md:inline">{rangeLabel(period, anchor, today)}</span>
              </>
            )}
          </p>
          <h1 className="text-[30px] font-bold leading-[1.1] tracking-[-0.025em] md:text-4xl">{title}</h1>
          {subtitle && <p className="mt-2 max-w-[640px] text-[15px] text-texto-2 md:mt-2.5 md:text-base">{subtitle}</p>}
        </div>
        {/* En móvil, las flechas junto al título */}
        {!all && (
          <div className="md:hidden">
            <Arrows prev={prevHref} next={nextHref} />
          </div>
        )}
      </div>

      <div className="flex w-full flex-wrap items-center gap-2.5 md:w-auto">
        {!all && (
          <div className="hidden md:block">
            <Arrows prev={prevHref} next={nextHref} />
          </div>
        )}
        <div role="group" aria-label="Escala de tiempo" className="flex flex-1 rounded-full bg-elevado p-[3px] md:flex-none">
          {PERIODS.filter((p) => !periods || periods.includes(p.key)).map((p) => {
            const active = !all && p.key === period;
            return (
              <Link
                key={p.key}
                href={href(basePath, p.key, today, today, extra)}
                aria-current={active ? "true" : undefined}
                className={`flex min-h-[38px] flex-1 items-center justify-center rounded-full px-[18px] text-[13px] no-underline md:text-sm ${
                  active
                    ? "bg-segmento-activo font-semibold text-texto shadow-[var(--segmento-sombra)]"
                    : "font-medium text-texto-2 hover:text-texto"
                }`}
              >
                {p.label}
              </Link>
            );
          })}
          {allTime && (
            <Link
              href={allTime.href}
              aria-current={all ? "true" : undefined}
              className={`flex min-h-[38px] flex-1 items-center justify-center rounded-full px-[18px] text-[13px] no-underline md:text-sm ${
                all ? "bg-segmento-activo font-semibold text-texto shadow-[var(--segmento-sombra)]" : "font-medium text-texto-2 hover:text-texto"
              }`}
            >
              Siempre
            </Link>
          )}
        </div>
      </div>
    </section>
  );
}
