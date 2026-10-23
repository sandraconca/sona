// Armazón de todas las páginas con datos: cabecera, navegación y pie.
// Las partes que dependen de la sesión o de la URL van dentro de <Suspense>:
// así el resto de la página se pinta al instante y esas partes llegan después.
import { Suspense } from "react";

import { AccountButton } from "@/components/account-button";
import { Logo } from "@/components/logo";
import { NowPlaying } from "@/components/now-playing";
import { TrackNav } from "@/components/track-nav";
import { UpdatedAt } from "@/components/updated-at";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="mx-auto flex max-w-[1220px] flex-col gap-4 px-[18px] pb-28 pt-4 md:gap-10 md:px-7 md:pb-11 md:pt-7">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <span className="md:hidden"><Logo small /></span>
        <span className="hidden md:block"><Logo /></span>
        <div className="flex items-center gap-3">
          <NowPlaying variant="header" />
          <AccountButton />
        </div>
      </header>

      {/* La navegación lee la URL (useSearchParams): necesita su propio Suspense */}
      <Suspense fallback={<div className="h-12 border-y border-tinta/15 max-md:h-11 max-md:border-0" />}>
        <TrackNav />
      </Suspense>

      <main id="contenido" className="flex flex-col gap-6 md:gap-10">
        {children}
      </main>

      <footer className="flex flex-wrap justify-between gap-2 border-t border-tinta/15 pt-4 text-xs text-tinta-2">
        <span>Sona · tu escucha en Last.fm y Spotify</span>
        <Suspense fallback={<span>Last.fm + Spotify</span>}>
          <UpdatedAt />
        </Suspense>
      </footer>

      <NowPlaying variant="floating" />
    </div>
  );
}
