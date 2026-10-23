"use client";
// Texto que puede no caber (nombres de pistas, álbumes y artistas).
//
// * Con ratón (escritorio): una línea con «…» (o dos, con lines={2}). Si el
//   texto está REALMENTE cortado (scrollWidth > clientWidth), al pasar el
//   ratón o al llegar con el teclado aparece un tooltip con el texto
//   completo. Escape lo cierra.
// * Sin ratón (móvil): hasta 2 líneas antes de cortarse; sin tooltip.
// * Lectores de pantalla: el texto completo sigue en el HTML (el corte es
//   solo visual) y, cuando hay corte, el tooltip queda enlazado con
//   aria-describedby.
// * Solo es enfocable con el tabulador cuando está cortado, para no añadir
//   paradas de teclado inútiles.

import { useCallback, useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";

type Tag = "span" | "h2" | "h3" | "p";

const TOOLTIP_MAX = 320; // ancho máximo del tooltip, en px

export function TruncText({
  text, children, lines = 1, as: El = "span", className = "", id, focusable = true,
}: {
  text: string;                 // texto completo (el del tooltip)
  children?: React.ReactNode;   // lo que se pinta, si no es solo el texto (p. ej. con dos colores)
  lines?: 1 | 2;                // líneas en escritorio antes de cortar
  as?: Tag;
  className?: string;
  id?: string;
  focusable?: boolean;          // false dentro de zonas aria-hidden (p. ej. "Ahora suena")
}) {
  const ref = useRef<HTMLElement>(null);
  const tipId = useId();
  const [cut, setCut] = useState(false);
  const [pos, setPos] = useState<{ left: number; top: number; above: boolean } | null>(null);

  // ¿Está cortado? Se mide al montar y cada vez que cambia el tamaño
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    // En vertical se exige que sobre al menos media línea: con interlineados
    // ajustados (titulares), las letras sobresalen un par de píxeles sin
    // que falte texto.
    const measure = () => {
      const lineHeight = parseFloat(getComputedStyle(el).lineHeight) || 16;
      setCut(el.scrollWidth > el.clientWidth + 1 || el.scrollHeight - el.clientHeight > lineHeight / 2);
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, [text]);

  const show = useCallback(() => {
    const el = ref.current;
    if (!el || !cut) return;
    const r = el.getBoundingClientRect();
    const width = Math.min(TOOLTIP_MAX, window.innerWidth - 16);
    const left = Math.max(8, Math.min(r.left, window.innerWidth - 8 - width));
    const above = r.top > 60; // si no hay sitio arriba, debajo
    setPos({ left, top: above ? r.top - 6 : r.bottom + 6, above });
  }, [cut]);
  const hide = useCallback(() => setPos(null), []);

  // Mientras se ve: Escape lo cierra y al desplazar la página desaparece
  useEffect(() => {
    if (!pos) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && hide();
    document.addEventListener("keydown", onKey);
    window.addEventListener("scroll", hide, { passive: true, capture: true });
    return () => {
      document.removeEventListener("keydown", onKey);
      window.removeEventListener("scroll", hide, { capture: true });
    };
  }, [pos, hide]);

  return (
    <>
      <El
        ref={ref as React.Ref<never>}
        id={id}
        tabIndex={cut && focusable ? 0 : undefined}
        aria-describedby={cut ? tipId : undefined}
        onMouseEnter={show}
        onMouseLeave={hide}
        onFocus={show}
        onBlur={hide}
        className={`${lines === 2 ? "trunc-2" : "trunc-1"} min-w-0 ${className}`}
      >
        {children ?? text}
      </El>
      {cut &&
        createPortal(
          <span
            id={tipId}
            role="tooltip"
            hidden={!pos}
            className="pointer-events-none fixed z-50 w-max rounded-lg bg-elevado px-2.5 py-1.5 text-[13px] font-medium leading-snug text-texto shadow-[0_8px_24px_rgba(0,0,0,0.3)]"
            style={{
              left: pos?.left ?? 0,
              top: pos?.top ?? 0,
              maxWidth: `min(${TOOLTIP_MAX}px, calc(100vw - 16px))`,
              transform: pos?.above ? "translateY(-100%)" : undefined,
            }}
          >
            {text}
          </span>,
          document.body,
        )}
    </>
  );
}
