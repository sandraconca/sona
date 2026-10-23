"use client";
// Navegación "tracklist": secciones numeradas como las pistas de un disco.
// Escritorio: barra centrada con subrayado de acento. Móvil: chips deslizables.
// Mantiene el periodo elegido (?p=…&d=…) al cambiar entre Resumen y Tops.

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";

const SECTIONS = [
  { num: "01", label: "Resumen", href: "/", keepPeriod: true },
  { num: "02", label: "Tops", href: "/tops", keepPeriod: true },
  { num: "03", label: "Reloj", href: "/reloj", keepPeriod: false },
  { num: "04", label: "Géneros", href: null },
  { num: "05", label: "Obsesión", href: null },
  { num: "06", label: "Descubrir", href: null },
  { num: "07", label: "Viaje en el tiempo", href: null },
] as const;

export function TrackNav() {
  const pathname = usePathname();
  const params = useSearchParams();
  const period = new URLSearchParams();
  for (const k of ["p", "d"]) {
    const v = params.get(k);
    if (v) period.set(k, v);
  }
  const qs = period.toString();

  const items = SECTIONS.map((s) => {
    const active = s.href !== null && (s.href === "/" ? pathname === "/" : pathname.startsWith(s.href));
    const href = s.href && (s.keepPeriod && qs ? `${s.href}?${qs}` : s.href);
    return { ...s, active, href };
  });

  return (
    <nav aria-label="Secciones">
      {/* Escritorio */}
      <ul className="hidden flex-wrap justify-center gap-x-1 border-y border-tinta/15 md:flex">
        {items.map((s) => (
          <li key={s.num}>
            {s.href ? (
              <Link
                href={s.href}
                aria-current={s.active ? "page" : undefined}
                className={`-mb-px flex min-h-12 items-baseline gap-2 border-b-[3px] px-3.5 pb-[13px] pt-[15px] text-[15px] no-underline ${
                  s.active
                    ? "border-acento font-bold text-tinta hover:text-tinta"
                    : "border-transparent font-medium text-tinta-2 hover:text-tinta"
                }`}
              >
                <span className={`font-display text-xs ${s.active ? "font-bold text-acento-texto" : "font-semibold text-[#6A6580]"}`}>
                  {s.num}
                </span>
                {s.label}
              </Link>
            ) : (
              <span
                aria-disabled="true"
                title="Próximamente"
                className="flex min-h-12 cursor-default items-baseline gap-2 border-b-[3px] border-transparent px-3.5 pb-[13px] pt-[15px] text-[15px] font-medium text-tinta-2/80"
              >
                <span className="font-display text-xs font-semibold text-[#6A6580]">{s.num}</span>
                {s.label}
                <span className="sr-only">(próximamente)</span>
              </span>
            )}
          </li>
        ))}
      </ul>

      {/* Móvil: chips */}
      <ul className="sin-scrollbar -mx-[18px] flex gap-2 overflow-x-auto whitespace-nowrap px-[18px] md:hidden">
        {items.map((s) => (
          <li key={s.num} className="flex-none">
            {s.href ? (
              <Link
                href={s.href}
                aria-current={s.active ? "page" : undefined}
                className={`flex min-h-11 items-center gap-1.5 rounded-full px-4 text-sm no-underline ${
                  s.active
                    ? "bg-tinta font-semibold text-white hover:text-white"
                    : "border border-tinta/20 font-medium text-tinta-3 hover:text-tinta"
                }`}
              >
                <span className={`font-display text-[11px] ${s.active ? "text-melocoton" : ""}`}>{s.num}</span>
                {s.label}
              </Link>
            ) : (
              <span
                aria-disabled="true"
                className="flex min-h-11 items-center gap-1.5 rounded-full border border-tinta/10 px-4 text-sm font-medium text-tinta-2/70"
              >
                <span className="font-display text-[11px]">{s.num}</span>
                {s.label}
                <span className="sr-only">(próximamente)</span>
              </span>
            )}
          </li>
        ))}
      </ul>
    </nav>
  );
}
