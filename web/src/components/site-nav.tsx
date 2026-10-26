"use client";
// Navegación entre secciones.
// * Escritorio (≥ 1024 px): cápsulas en la barra superior; la activa con fondo.
// * Móvil y tableta: botón de menú que abre un panel lateral (diálogo
//   accesible: foco atrapado dentro, Escape cierra, aria-expanded en el botón
//   y el foco vuelve al botón al cerrar).
// Mantiene el periodo elegido (?p=…&d=…) al cambiar entre Resumen y Tops.

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { Logo } from "@/components/logo";
import { NowPlayingCard } from "@/components/now-playing";

type Section = { label: string; href: string | null; keepPeriod: boolean; icon: React.ReactNode };

// Iconos de trazo (24 × 24) del menú móvil
const ic = (d: React.ReactNode) => (
  <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
    {d}
  </svg>
);

const SECTIONS: Section[] = [
  { label: "Resumen", href: "/", keepPeriod: true, icon: ic(<path d="M3.5 10.5 L12 3.5 L20.5 10.5 V19.5 a1 1 0 0 1 -1 1 H14.5 V14.5 H9.5 V20.5 H4.5 a1 1 0 0 1 -1 -1 Z" />) },
  { label: "Tops", href: "/tops", keepPeriod: true, icon: ic(<><path d="M4 6 H20" /><path d="M4 12 H15" /><path d="M4 18 H10" /></>) },
  { label: "Reloj", href: "/reloj", keepPeriod: false, icon: ic(<><circle cx="12" cy="12" r="8.5" /><path d="M12 7.5 V12 L15 14" /></>) },
  { label: "Géneros", href: "/generos", keepPeriod: false, icon: ic(<><rect x="4" y="4" width="7" height="7" rx="1.5" /><rect x="13" y="4" width="7" height="7" rx="1.5" /><rect x="4" y="13" width="7" height="7" rx="1.5" /><rect x="13" y="13" width="7" height="7" rx="1.5" /></>) },
  { label: "Obsesión", href: "/obsesion", keepPeriod: false, icon: ic(<><path d="M17 3 L20 6 L17 9" /><path d="M4 11 V10 a4 4 0 0 1 4 -4 H20" /><path d="M7 21 L4 18 L7 15" /><path d="M20 13 V14 a4 4 0 0 1 -4 4 H4" /></>) },
  { label: "Descubrir", href: "/descubrir", keepPeriod: false, icon: ic(<><circle cx="12" cy="12" r="8.5" /><path d="M15.5 8.5 L13.5 13.5 L8.5 15.5 L10.5 10.5 Z" /></>) },
  { label: "Viaje en el tiempo", href: "/viaje", keepPeriod: false, icon: ic(<><path d="M4 12 a8 8 0 1 0 2.4 -5.7" /><path d="M4 4 V8 H8" /><path d="M12 8 V12 L14.5 13.5" /></>) },
  // Fase 6: listas para crear en Spotify (una lista con una nota)
  { label: "Playlists", href: "/playlists", keepPeriod: false, icon: ic(<><path d="M4 6 H14" /><path d="M4 11 H14" /><path d="M4 16 H10" /><path d="M18 17 V6 L21 5" /><circle cx="16" cy="17" r="2" /></>) },
];

/** Secciones con su enlace (conservando el periodo) y cuál está activa. */
function useSections() {
  const pathname = usePathname();
  const params = useSearchParams();
  const period = new URLSearchParams();
  for (const k of ["p", "d"]) {
    const v = params.get(k);
    if (v) period.set(k, v);
  }
  const qs = period.toString();
  return SECTIONS.map((s) => ({
    ...s,
    active: s.href !== null && (s.href === "/" ? pathname === "/" : pathname.startsWith(s.href)),
    link: s.href && (s.keepPeriod && qs ? `${s.href}?${qs}` : s.href),
  }));
}

/** Cápsulas de la barra superior (escritorio). */
export function SectionsBar() {
  const items = useSections();
  return (
    <nav aria-label="Secciones">
      <ul className="flex gap-0.5 whitespace-nowrap">
        {items.map((s) => (
          <li key={s.label}>
            {s.link ? (
              <Link
                href={s.link}
                // Precarga completa (con los datos) en cuanto la barra está en
                // pantalla: al hacer clic, la sección aparece sin esperar.
                prefetch={true}
                aria-current={s.active ? "page" : undefined}
                className={`flex min-h-11 items-center rounded-full px-[15px] text-sm no-underline ${
                  s.active ? "bg-elevado font-semibold text-texto" : "font-medium text-texto-2 hover:text-texto"
                }`}
              >
                {s.label}
              </Link>
            ) : (
              <span
                aria-disabled="true"
                title="Próximamente"
                className="flex min-h-11 cursor-default items-center rounded-full px-[15px] text-sm font-medium text-texto-2/70"
              >
                {s.label}
                <span className="sr-only"> (próximamente)</span>
              </span>
            )}
          </li>
        ))}
      </ul>
    </nav>
  );
}

/** Botón de menú + panel lateral (móvil y tableta). */
export function MobileMenu() {
  const items = useSections();
  const [open, setOpen] = useState(false);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);

  const close = useCallback(() => {
    setOpen(false);
    buttonRef.current?.focus(); // el foco vuelve a donde estaba
  }, []);

  useEffect(() => {
    if (!open) return;
    const panel = panelRef.current!;
    const focusables = () =>
      Array.from(panel.querySelectorAll<HTMLElement>('a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])'));
    closeRef.current?.focus(); // al abrir, el foco va al botón de cerrar

    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        close();
      } else if (e.key === "Tab") {
        // Foco atrapado: del último salta al primero y al revés
        const f = focusables();
        const first = f[0];
        const last = f[f.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    document.addEventListener("keydown", onKey);
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden"; // la página de detrás no se desplaza
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = overflow;
    };
  }, [open, close]);

  return (
    <>
      <button
        ref={buttonRef}
        type="button"
        aria-label="Abrir menú"
        aria-expanded={open}
        aria-controls="menu-movil"
        onClick={() => setOpen(true)}
        className="flex size-11 items-center justify-center rounded-full text-texto"
      >
        <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
          <path d="M4 7 H20" /><path d="M4 12 H20" /><path d="M4 17 H20" />
        </svg>
      </button>

      {/* El panel se monta directamente en <body> (portal): dentro de la barra
          superior, su efecto cristal (backdrop-filter) encerraría el
          "position: fixed" en la propia barra. */}
      {open && createPortal(
        <div className="fixed inset-0 z-40">
          {/* Fondo oscurecido: un clic fuera cierra (no entra en el orden del tabulador) */}
          <div aria-hidden="true" onClick={close} className="absolute inset-0 bg-black/55" />
          <div
            ref={panelRef}
            id="menu-movil"
            role="dialog"
            aria-modal="true"
            aria-label="Menú"
            className="cajon-entra absolute inset-y-0 left-0 flex w-[300px] max-w-[85vw] flex-col gap-[18px] border-r border-divisor bg-cajon px-3 pb-[calc(18px+env(safe-area-inset-bottom))] pt-[calc(14px+env(safe-area-inset-top))] shadow-[12px_0_40px_rgba(0,0,0,0.35)]"
          >
            <div className="flex items-center justify-between pl-2">
              <Logo small />
              <button
                ref={closeRef}
                type="button"
                aria-label="Cerrar menú"
                onClick={close}
                className="flex size-11 items-center justify-center rounded-full bg-elevado text-texto"
              >
                <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
                  <path d="M4 4 L12 12 M12 4 L4 12" />
                </svg>
              </button>
            </div>
            <nav aria-label="Secciones">
              <ul className="flex flex-col gap-0.5">
                {items.map((s) => (
                  <li key={s.label}>
                    {s.link ? (
                      <Link
                        href={s.link}
                        aria-current={s.active ? "page" : undefined}
                        onClick={() => setOpen(false)}
                        className={`flex min-h-12 items-center gap-3.5 rounded-xl px-3 text-base text-texto no-underline ${
                          s.active ? "bg-elevado font-semibold" : "font-medium"
                        }`}
                      >
                        <span className={s.active ? "text-acento-texto" : "text-texto-2"}>{s.icon}</span>
                        {s.label}
                      </Link>
                    ) : (
                      <span aria-disabled="true" className="flex min-h-12 items-center gap-3.5 rounded-xl px-3 text-base font-medium text-texto-2">
                        <span>{s.icon}</span>
                        {s.label}
                        <span className="ml-auto text-xs">Próximamente</span>
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </nav>
            <div className="mt-auto">
              <NowPlayingCard />
            </div>
          </div>
        </div>,
        document.body,
      )}
    </>
  );
}
