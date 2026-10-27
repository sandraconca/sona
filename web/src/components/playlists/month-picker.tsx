"use client";
// Selector de mes compacto. El diálogo nativo mantiene el foco dentro;
// Escape, elegir un mes o pulsar fuera lo cierran y devuelven el foco al botón.
import { usePathname, useRouter } from "next/navigation";
import { useId, useRef, useState } from "react";

import { monthLabel, monthShort } from "@/lib/playlists";
import type { PlaylistMonth } from "@/lib/types";

export type CalendarMonth = PlaylistMonth & { hasData: boolean };

export function MonthPicker({ months, selected, today }: {
  months: CalendarMonth[];
  selected: string;
  today: string;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const button = useRef<HTMLButtonElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const id = useId();
  const [open, setOpen] = useState(false);
  const [year, setYear] = useState(Number(selected.slice(0, 4)));
  const [position, setPosition] = useState({ left: 16, top: 120 });
  const firstYear = Number(months[0]?.month.slice(0, 4) ?? selected.slice(0, 4));
  const lastYear = Number(months.at(-1)?.month.slice(0, 4) ?? selected.slice(0, 4));
  const currentMonth = `${today.slice(0, 7)}-01`;

  const close = () => dialog.current?.close();
  const show = () => {
    const rect = button.current!.getBoundingClientRect();
    setYear(Number(selected.slice(0, 4)));
    setPosition({
      left: Math.max(12, Math.min(rect.right - 300, window.innerWidth - 312)),
      top: Math.max(12, Math.min(rect.bottom + 8, window.innerHeight - 350)),
    });
    setOpen(true);
    dialog.current?.showModal();
    // Enfocar el mes elegido si está disponible, o la primera opción del año.
    dialog.current?.querySelector<HTMLButtonElement>('[aria-pressed="true"]')?.focus({ preventScroll: true });
  };

  return (
    <div className="min-w-0">
      <button ref={button} type="button" onClick={show} aria-haspopup="dialog" aria-expanded={open} aria-controls={id}
        className="flex min-h-11 items-center justify-center gap-2.5 rounded-full border border-divisor px-4 text-sm font-semibold whitespace-nowrap hover:bg-elevado">
        <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.5">
          <rect x="2" y="3" width="12" height="11" rx="2" /><path d="M2 6.5 H14 M5.5 1.5 V4 M10.5 1.5 V4" strokeLinecap="round" />
        </svg>
        <span className="first-letter:uppercase">{monthLabel(selected).replace(" de ", " ")}</span>
        <span aria-hidden="true">{open ? "▴" : "▾"}</span>
      </button>
      <dialog ref={dialog} id={id} aria-label="Elegir mes" onClose={() => { setOpen(false); button.current?.focus({ preventScroll: true }); }}
        onClick={(event) => {
          const rect = event.currentTarget.getBoundingClientRect();
          if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) close();
        }}
        className="fixed m-0 w-[300px] max-w-[calc(100vw-24px)] rounded-[18px] border border-divisor bg-superficie p-3.5 text-texto shadow-[0_24px_60px_rgba(0,0,0,0.35)] backdrop:bg-transparent"
        style={position}>
        <div className="mb-3 flex items-center justify-between">
          <button type="button" aria-label="Año anterior" disabled={year <= firstYear} onClick={() => setYear(year - 1)}
            className="flex size-11 items-center justify-center rounded-full bg-elevado text-xl disabled:opacity-35">‹</button>
          <span aria-live="polite" className="text-[17px] font-bold">{year}</span>
          <button type="button" aria-label="Año siguiente" disabled={year >= lastYear} onClick={() => setYear(year + 1)}
            className="flex size-11 items-center justify-center rounded-full bg-elevado text-xl disabled:opacity-35">›</button>
        </div>
        <div className="grid grid-cols-3 gap-1.5">
          {Array.from({ length: 12 }, (_, i) => {
            const month = `${year}-${String(i + 1).padStart(2, "0")}-01`;
            const item = months.find((m) => m.month === month);
            const chosen = month === selected;
            const created = item?.playlist_status === "complete";
            const current = month === currentMonth;
            const disabled = !item?.hasData;
            return (
              <button key={month} type="button" disabled={disabled} aria-pressed={chosen}
                aria-label={`${monthLabel(month)}${created ? ", ya en tu Spotify" : ""}${current ? ", en curso" : ""}${disabled ? ", sin datos" : ""}`}
                onClick={() => { close(); router.push(`${pathname}?m=${month.slice(0, 7)}`, { scroll: false }); }}
                className={`flex min-h-[52px] flex-col items-center justify-center gap-0.5 rounded-xl text-sm disabled:opacity-35 ${chosen ? "bg-texto font-bold text-fondo" : "bg-elevado font-medium hover:bg-divisor"}`}>
                <span className="capitalize">{monthShort(month)}</span>
                <span className="min-h-3 text-[10px] leading-3">{created ? current ? "✓ · en curso" : "✓" : current ? "en curso" : ""}</span>
              </button>
            );
          })}
        </div>
        <p className="mt-3 text-xs text-texto-2">✓ = ya está en tu Spotify</p>
      </dialog>
    </div>
  );
}
