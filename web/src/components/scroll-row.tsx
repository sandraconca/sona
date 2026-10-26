"use client";
// Fila que se desliza en horizontal ("Tal día como hoy", historial de
// obsesiones, río en móvil…). En el móvil se desliza con el dedo; en
// escritorio, con la rueda del ratón no se puede (solo mueve en vertical) y la
// barra de desplazamiento va oculta, así que se añaden dos botones ‹ › que
// aparecen solo si queda contenido a ese lado. También se mueve con el teclado
// (flechas) al enfocar la fila.

import { useCallback, useEffect, useRef, useState } from "react";

const BTN =
  "absolute top-1/2 z-10 hidden size-11 -translate-y-1/2 items-center justify-center rounded-full border border-divisor bg-elevado text-texto shadow-[0_4px_14px_rgba(0,0,0,0.25)] md:flex";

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

export function ScrollRow({ label, className, children }: {
  label: string;          // nombre de la región para lectores de pantalla
  className: string;      // clases del contenedor que se desplaza (márgenes, relleno…)
  children: React.ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [edges, setEdges] = useState({ prev: false, next: false });

  // ¿Queda contenido a la izquierda / a la derecha?
  const update = useCallback(() => {
    const el = ref.current;
    if (!el) return;
    setEdges({ prev: el.scrollLeft > 4, next: el.scrollLeft + el.clientWidth < el.scrollWidth - 4 });
  }, []);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    // Si dentro hay un elemento elegido (aria-current), la fila empieza con él a la vista
    const current = el.querySelector<HTMLElement>('[aria-current="true"], [aria-current="page"]');
    if (current) {
      const left = current.offsetLeft - el.offsetLeft - (el.clientWidth - current.offsetWidth) / 2;
      el.scrollLeft = Math.max(0, left);
    }
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, [update]);

  // Avanza casi una pantalla de la fila (deja ver el último elemento como referencia)
  const move = (dir: -1 | 1) => {
    const el = ref.current;
    if (!el) return;
    const smooth = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.scrollBy({ left: dir * el.clientWidth * 0.85, behavior: smooth ? "smooth" : "auto" });
  };

  return (
    <div className="relative">
      <div ref={ref} onScroll={update} tabIndex={0} role="region" aria-label={label} className={`sin-scrollbar overflow-x-auto ${className}`}>
        {children}
      </div>
      {edges.prev && (
        <button type="button" onClick={() => move(-1)} aria-label="Ver los anteriores" className={`${BTN} -left-3`}>
          <Arrow dir="prev" />
        </button>
      )}
      {edges.next && (
        <button type="button" onClick={() => move(1)} aria-label="Ver los siguientes" className={`${BTN} -right-3`}>
          <Arrow dir="next" />
        </button>
      )}
    </div>
  );
}
