"use client";
// Botón redondo con la inicial: abre un menú mínimo con "Cerrar sesión".
// Usa <details>, que funciona con teclado y lectores de pantalla sin JS extra.

import { signOut } from "@/app/login/actions";

export function AccountButton() {
  return (
    <details className="relative">
      <summary
        aria-label="Cuenta y ajustes"
        className="flex size-11 cursor-pointer list-none items-center justify-center rounded-full bg-white font-display text-[17px] font-bold text-tinta md:size-12 [&::-webkit-details-marker]:hidden"
      >
        S
      </summary>
      <div className="absolute right-0 top-14 z-30 min-w-48 rounded-2xl bg-white p-2 shadow-[0_12px_32px_rgba(31,27,46,0.18)]">
        <form action={signOut}>
          <button type="submit" className="min-h-11 w-full rounded-xl px-4 text-left text-[15px] font-medium hover:bg-lavanda">
            Cerrar sesión
          </button>
        </form>
      </div>
    </details>
  );
}
