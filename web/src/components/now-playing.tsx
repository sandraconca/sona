"use client";
// "Ahora suena": cápsula en la barra superior (escritorio), reproductor
// flotante abajo (móvil) y tarjeta dentro del menú móvil.
//
// Una sola consulta para todos: NowPlayingProvider pregunta a /api/now-playing
// cada 30 s, SOLO con la pestaña visible, y reparte el resultado por contexto
// (antes cada variante hacía su propia consulta).

import { createContext, useContext, useEffect, useState } from "react";

import { TruncText } from "@/components/trunc-text";
import { relativeTime } from "@/lib/format";
import { sizedImage } from "@/lib/images";
import type { NowPlaying as NP } from "@/lib/now-playing";

const POLL_MS = 30_000;

const NowPlayingContext = createContext<NP | null>(null);

export function NowPlayingProvider({ children }: { children: React.ReactNode }) {
  const [data, setData] = useState<NP | null>(null);

  useEffect(() => {
    let timer: ReturnType<typeof setInterval> | undefined;
    let cancelled = false;

    const load = async () => {
      try {
        const res = await fetch("/api/now-playing", { cache: "no-store" });
        if (res.ok && !cancelled) setData(await res.json());
      } catch {
        /* sin conexión: se reintenta en el siguiente ciclo */
      }
    };
    const start = () => {
      load();
      timer = setInterval(load, POLL_MS);
    };
    const stop = () => timer && clearInterval(timer);
    const onVisibility = () => (document.visibilityState === "visible" ? start() : stop());

    if (document.visibilityState === "visible") start();
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      cancelled = true;
      stop();
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, []);

  return <NowPlayingContext.Provider value={data}>{children}</NowPlayingContext.Provider>;
}

function useNowPlaying() {
  const np = useContext(NowPlayingContext);
  if (!np) return null;
  const label = np.nowPlaying ? "Ahora suena" : `Última escucha · ${relativeTime(np.playedAt)}`;
  return { np, label, sr: `${label}: ${np.track}, de ${np.artist}` };
}

function Equalizer({ height }: { height: number }) {
  // Tres barritas en el color de acento (animadas si el sistema lo permite)
  return (
    <span aria-hidden="true" className="sona-eq ml-0.5 flex flex-none items-end gap-0.5" style={{ height }}>
      <span className="w-[3px] rounded-[2px] bg-acento" style={{ height: height * 0.5 }} />
      <span className="w-[3px] rounded-[2px] bg-acento" style={{ height }} />
      <span className="w-[3px] rounded-[2px] bg-acento" style={{ height: height * 0.7 }} />
    </span>
  );
}

function Cover({ src, size }: { src: string | null; size: number }) {
  return src ? (
    <img src={sizedImage(src, size)!} alt="" width={size} height={size} className="flex-none rounded-miniatura object-cover" style={{ width: size, height: size }} />
  ) : (
    <span aria-hidden="true" className="flex-none rounded-miniatura bg-divisor" style={{ width: size, height: size }} />
  );
}

/** Cápsula de la barra superior (escritorio desde 1320 px; por debajo no
 *  cabe junto a las secciones y se usa el reproductor flotante). */
export function NowPlayingPill() {
  const x = useNowPlaying();
  if (!x) return null;
  const { np, label, sr } = x;
  return (
    <div
      role="status"
      aria-label={sr}
      className="hidden min-h-11 max-w-[280px] items-center gap-2.5 rounded-full bg-elevado py-1 pl-1 pr-3.5 min-[1320px]:flex"
    >
      <Cover src={np.image} size={36} />
      <span className="flex min-w-0 flex-col leading-tight" aria-hidden="true">
        <span className="text-[11px] text-texto-2">{label}</span>
        <TruncText text={`${np.track} · ${np.artist}`} focusable={false} className="text-[13px] font-semibold">
          {np.track} <span className="font-normal text-texto-2">· {np.artist}</span>
        </TruncText>
      </span>
      {np.nowPlaying && <Equalizer height={13} />}
    </div>
  );
}

/** Reproductor flotante abajo (móvil, tableta y escritorio estrecho), con efecto cristal. */
export function NowPlayingFloating() {
  const x = useNowPlaying();
  if (!x) return null;
  const { np, label, sr } = x;
  return (
    <div
      role="status"
      aria-label={sr}
      className="cristal fixed inset-x-2.5 bottom-[calc(1rem+env(safe-area-inset-bottom))] z-20 flex md:left-auto md:right-6 md:w-[360px] items-center gap-2.5 rounded-2xl border border-divisor py-2 pl-2 pr-3.5 shadow-[0_8px_24px_rgba(0,0,0,0.3)] min-[1320px]:hidden"
    >
      <Cover src={np.image} size={40} />
      <span className="flex min-w-0 flex-1 flex-col leading-[1.3]" aria-hidden="true">
        <TruncText text={np.track} focusable={false} className="text-sm font-semibold" />
        <TruncText text={`${np.artist} · ${label.toLowerCase()}`} focusable={false} className="text-xs text-texto-2" />
      </span>
      {np.nowPlaying && <Equalizer height={16} />}
    </div>
  );
}

/** Tarjeta al pie del menú móvil. */
export function NowPlayingCard() {
  const x = useNowPlaying();
  if (!x) return null;
  const { np, label, sr } = x;
  return (
    <div role="status" aria-label={sr} className="flex items-center gap-2.5 rounded-[14px] bg-elevado p-2">
      <Cover src={np.image} size={44} />
      <span className="flex min-w-0 flex-1 flex-col leading-[1.3]" aria-hidden="true">
        <span className="text-[11px] text-texto-2">{label}</span>
        <TruncText text={np.track} focusable={false} className="text-sm font-semibold" />
        <TruncText text={np.artist} focusable={false} className="text-xs text-texto-2" />
      </span>
      {np.nowPlaying && <Equalizer height={14} />}
    </div>
  );
}
