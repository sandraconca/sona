"use client";
// Botón redondo con la inicial: abre un menú con el tema (Sistema · Oscuro ·
// Claro), "Cambiar contraseña" y "Cerrar sesión". Usa <details>, que funciona con teclado y
// lectores de pantalla sin JS extra.
//
// El tema elegido se guarda en el navegador (localStorage) y se aplica
// poniendo data-theme en <html>; "Sistema" lo quita y manda la preferencia
// del sistema operativo. El script de theme-script.tsx lo reaplica al cargar.

import Link from "next/link";
import { useEffect, useId, useState } from "react";

import { signOut } from "@/app/login/actions";
import { THEME_KEY } from "@/components/theme-script";
import { DEMO } from "@/lib/demo-config";

type Theme = "system" | "dark" | "light";

const OPTIONS: { value: Theme; label: string }[] = [
  { value: "system", label: "Sistema" },
  { value: "dark", label: "Oscuro" },
  { value: "light", label: "Claro" },
];

function applyTheme(t: Theme) {
  const root = document.documentElement;
  if (t === "system") delete root.dataset.theme;
  else root.dataset.theme = t;
  try {
    if (t === "system") localStorage.removeItem(THEME_KEY);
    else localStorage.setItem(THEME_KEY, t);
  } catch {
    /* almacenamiento bloqueado: el tema dura hasta recargar */
  }
  // Hay dos menús de cuenta (escritorio y móvil): que el otro se entere
  window.dispatchEvent(new Event(THEME_KEY));
}

function readTheme(): Theme {
  const t = document.documentElement.dataset.theme;
  return t === "dark" || t === "light" ? t : "system";
}

export function AccountButton() {
  const [theme, setTheme] = useState<Theme>("system");
  const group = useId(); // nombre único del grupo de opciones (hay dos menús)

  // Al montar, leer lo que ya aplicó el script del <head>, y seguir los
  // cambios hechos desde el otro menú
  useEffect(() => {
    const sync = () => setTheme(readTheme());
    sync();
    window.addEventListener(THEME_KEY, sync);
    return () => window.removeEventListener(THEME_KEY, sync);
  }, []);

  const choose = (t: Theme) => applyTheme(t);

  return (
    <details className="relative">
      <summary
        aria-label="Cuenta y ajustes"
        className="flex size-11 cursor-pointer list-none items-center justify-center rounded-full bg-elevado text-[15px] font-bold text-texto [&::-webkit-details-marker]:hidden"
      >
        S
      </summary>
      <div className="absolute right-0 top-[52px] z-30 flex min-w-60 flex-col gap-2 rounded-panel border border-divisor bg-superficie p-2 shadow-[0_12px_32px_rgba(0,0,0,0.3)]">
        <fieldset className="flex flex-col gap-2 px-2 pt-1.5">
          <legend className="mb-2 text-xs font-medium text-texto-2">Tema</legend>
          <div className="flex rounded-full bg-elevado p-[3px]">
            {OPTIONS.map((o) => (
              <label
                key={o.value}
                className={`flex min-h-[38px] flex-1 cursor-pointer items-center justify-center rounded-full px-3 text-[13px] has-[:focus-visible]:outline has-[:focus-visible]:outline-[3px] has-[:focus-visible]:outline-acento-texto ${
                  theme === o.value
                    ? "bg-segmento-activo font-semibold text-texto shadow-[var(--segmento-sombra)]"
                    : "font-medium text-texto-2"
                }`}
              >
                <input
                  type="radio"
                  name={group}
                  value={o.value}
                  checked={theme === o.value}
                  onChange={() => choose(o.value)}
                  className="sr-only"
                />
                {o.label}
              </label>
            ))}
          </div>
        </fieldset>
        {/* En la demo no hay sesión: solo el tema */}
        {!DEMO && <>
        <div className="border-t border-divisor pt-2">
          <Link
            href="/cuenta"
            className="flex min-h-11 w-full items-center rounded-xl px-3 text-[15px] font-medium text-texto no-underline hover:bg-elevado"
          >
            Cambiar contraseña
          </Link>
        </div>
        <form action={signOut} className="border-t border-divisor pt-2">
          <button type="submit" className="min-h-11 w-full rounded-xl px-3 text-left text-[15px] font-medium hover:bg-elevado">
            Cerrar sesión
          </button>
        </form>
        </>}
      </div>
    </details>
  );
}
