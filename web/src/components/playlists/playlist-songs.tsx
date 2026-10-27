"use client";
// La selección llega ordenada desde la base. Este componente solo abre y
// cierra su presentación; al cambiar de mes se monta plegado de nuevo.
import { useId, useState } from "react";

export function PlaylistSongs({ count, children }: { count: number; children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <div className="border-t border-divisor">
      <button type="button" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}
        className="flex min-h-12 w-full items-center justify-center gap-2 rounded-b-panel px-4 py-3 text-sm font-semibold text-texto-2 hover:text-texto">
        {open ? "Ocultar canciones" : `Ver las ${count} canciones`}
        <span aria-hidden="true">{open ? "▴" : "▾"}</span>
      </button>
      <div id={id} hidden={!open} className="px-3 pb-5 md:px-6">{children}</div>
    </div>
  );
}
