// Cabecera del periodo: etiqueta de rango en versalitas, título enorme,
// flechas anterior/siguiente y control Día · Semana · Mes · Año.
// Todo son enlaces (?p=semana&d=2026-10-22): funciona sin JavaScript, con
// teclado, y cada periodo tiene su propia URL que se puede guardar.
import Link from "next/link";

import {
  PERIODS, periodTitle, rangeLabel, rangeLabelShort, shiftPeriod, slugOf,
} from "@/lib/period";
import type { PeriodKey } from "@/lib/types";

function href(basePath: string, period: PeriodKey, anchor: string, today: string) {
  const qs = new URLSearchParams({ p: slugOf(period) });
  if (anchor !== today) qs.set("d", anchor);
  return `${basePath}?${qs}`;
}

function Arrow({ dir }: { dir: "prev" | "next" }) {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
      <path
        d={dir === "prev" ? "M10 3 L5 8 L10 13" : "M6 3 L11 8 L6 13"}
        fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"
      />
    </svg>
  );
}

export function PeriodHeader({ period, anchor, today, basePath, eyebrow }: {
  period: PeriodKey; anchor: string; today: string; basePath: string; eyebrow?: string;
}) {
  const prev = shiftPeriod(period, anchor, -1, today);
  const next = shiftPeriod(period, anchor, 1, today);
  const title = periodTitle(period, anchor, today);
  const range = rangeLabel(period, anchor, today);
  const arrowCls =
    "flex size-11 items-center justify-center rounded-full border border-tinta/20 text-tinta hover:bg-tinta/5 hover:text-tinta";

  return (
    <section aria-label="Periodo" className="flex flex-wrap items-end justify-between gap-3 md:gap-6">
      <div className="flex flex-wrap items-end gap-[18px]">
        <div>
          <p className="mb-1 text-[11px] font-semibold uppercase tracking-[0.1em] text-tinta-2 md:mb-1.5 md:text-[13px]">
            {eyebrow && <span>{eyebrow} · </span>}
            <span className="md:hidden">{rangeLabelShort(period, anchor, today)}</span>
            <span className="hidden md:inline">{range}</span>
          </p>
          <h1 className="font-display text-[42px] font-semibold leading-[0.95] tracking-[-0.045em] md:text-[72px]">{title}</h1>
        </div>
        <div className="hidden gap-1.5 pb-1.5 md:flex">
          {prev ? (
            <Link href={href(basePath, period, prev, today)} aria-label="Periodo anterior" className={arrowCls}><Arrow dir="prev" /></Link>
          ) : null}
          {next ? (
            <Link href={href(basePath, period, next, today)} aria-label="Periodo siguiente" className={arrowCls}><Arrow dir="next" /></Link>
          ) : (
            <span aria-hidden="true" className={`${arrowCls} opacity-30`}><Arrow dir="next" /></span>
          )}
        </div>
      </div>

      <div role="group" aria-label="Escala de tiempo" className="flex gap-0.5 rounded-full bg-tinta/[0.07] p-[3px] md:p-1">
        {PERIODS.map((p) => {
          const active = p.key === period;
          return (
            <Link
              key={p.key}
              href={href(basePath, p.key, today, today)}
              aria-current={active ? "true" : undefined}
              aria-label={p.label}
              className={`flex min-h-9 min-w-8 items-center justify-center rounded-full text-[13px] no-underline md:min-h-[42px] md:px-[22px] md:text-sm ${
                active ? "bg-tinta font-semibold text-white hover:text-white" : "font-medium text-tinta-3 hover:text-tinta"
              }`}
            >
              <span className="md:hidden" aria-hidden="true">{p.short}</span>
              <span className="hidden md:inline">{p.label}</span>
            </Link>
          );
        })}
      </div>

      {/* Flechas en móvil: debajo, a ancho completo */}
      <div className="flex w-full justify-between md:hidden">
        {prev ? (
          <Link href={href(basePath, period, prev, today)} className="flex min-h-11 items-center gap-1 text-sm font-semibold no-underline">
            <Arrow dir="prev" /> Anterior
          </Link>
        ) : <span />}
        {next && (
          <Link href={href(basePath, period, next, today)} className="flex min-h-11 items-center gap-1 text-sm font-semibold no-underline">
            Siguiente <Arrow dir="next" />
          </Link>
        )}
      </div>
    </section>
  );
}
