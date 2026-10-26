// Armazón de todas las páginas con datos: barra superior, contenido y pie.
// Las partes que dependen de la sesión o de la URL van dentro de <Suspense>:
// así el resto de la página se pinta al instante y esas partes llegan después.
//
// El contenedor raíz es "relative isolate": las páginas pueden pintar detrás
// un degradado ambiental (ver ambient.tsx) que empieza bajo la barra superior.
import { Suspense } from "react";

import { AccountButton } from "@/components/account-button";
import { Logo } from "@/components/logo";
import { NowPlayingFloating, NowPlayingPill, NowPlayingProvider } from "@/components/now-playing";
import { MobileMenu, SectionsBar } from "@/components/site-nav";
import { UpdatedAt } from "@/components/updated-at";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <NowPlayingProvider>
      <div className="relative isolate min-h-dvh">
        {/* Barra superior a todo el ancho, fija arriba y con efecto cristal */}
        {/* pt/px safe-area: en la app instalada del iPhone, bajo la barra de estado y la muesca */}
        <header className="cristal sticky top-0 z-30 border-b border-divisor pt-[env(safe-area-inset-top)] pl-[env(safe-area-inset-left)] pr-[env(safe-area-inset-right)]">
          {/* Escritorio: logo · secciones · Ahora suena · cuenta */}
          {/* Más ancha que el contenido (1220 px): con 8 secciones y «Ahora suena» hacen falta ~1260 px.
              La cápsula solo aparece desde 1320 px de ventana; por debajo, el reproductor flotante. */}
          <div className="mx-auto hidden max-w-[1440px] items-center justify-between gap-5 px-8 py-2.5 lg:flex">
            <Logo />
            {/* Las secciones leen la URL (useSearchParams): necesitan su propio Suspense */}
            {/* flex-1: las secciones no se mueven cuando aparece "Ahora suena" */}
            <div className="ml-6 min-w-0 flex-1">
              <Suspense fallback={<div className="h-11" />}>
                <SectionsBar />
              </Suspense>
            </div>
            <div className="flex items-center gap-2.5">
              <NowPlayingPill />
              <AccountButton />
            </div>
          </div>
          {/* Móvil y tableta: menú · logo · cuenta */}
          <div className="flex items-center justify-between px-3 py-2.5 lg:hidden">
            <Suspense fallback={<div className="size-11" />}>
              <MobileMenu />
            </Suspense>
            <Logo small />
            <AccountButton />
          </div>
        </header>

        <div className="mx-auto flex max-w-[1220px] flex-col gap-4 px-4 pb-28 pt-[18px] md:gap-8 md:px-8 md:pt-10 min-[1320px]:pb-12">
          <main id="contenido" className="flex flex-col gap-4 md:gap-8">
            <Suspense fallback={null}>
              <UpdatedAt />
            </Suspense>
            {children}
          </main>

          <footer className="flex flex-wrap justify-between gap-2 border-t border-divisor pt-4 text-xs leading-normal text-texto-2">
            <span>Sona · tu escucha en Last.fm y Spotify</span>
          </footer>
        </div>

        <NowPlayingFloating />
      </div>
    </NowPlayingProvider>
  );
}
