"use client";
// "Ahora suena": píldora en la cabecera (escritorio) y flotante abajo (móvil).
// Pregunta a /api/now-playing cada 30 s, SOLO con la pestaña visible.

import { useEffect, useState } from "react";

import { relativeTime } from "@/lib/format";
import type { NowPlaying as NP } from "@/lib/lastfm";

const POLL_MS = 30_000;

function useNowPlaying() {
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

  return data;
}

function Equalizer({ height }: { height: number }) {
  // Tres barritas melocotón (animadas si el sistema lo permite)
  return (
    <span aria-hidden="true" className="sona-eq ml-1 flex items-end gap-0.5" style={{ height }}>
      <span className="w-[3px] rounded-[2px] bg-melocoton" style={{ height: height * 0.5 }} />
      <span className="w-[3px] rounded-[2px] bg-melocoton" style={{ height }} />
      <span className="w-[3px] rounded-[2px] bg-melocoton" style={{ height: height * 0.7 }} />
    </span>
  );
}

export function NowPlaying({ variant }: { variant: "header" | "floating" }) {
  const np = useNowPlaying();
  if (!np) return null;

  const label = np.nowPlaying ? "Ahora suena" : `Última escucha · ${relativeTime(np.playedAt)}`;
  const sr = `${label}: ${np.track}, de ${np.artist}`;

  if (variant === "floating") {
    return (
      <div
        role="status"
        aria-label={sr}
        className="fixed inset-x-3.5 bottom-4 z-20 flex min-h-[58px] items-center gap-3 rounded-full bg-tinta py-2 pl-2 pr-[18px] text-white shadow-[0_10px_30px_rgba(31,27,46,0.25)] md:hidden"
      >
        {np.image && <img src={np.image} alt="" width={42} height={42} className="size-[42px] flex-none rounded-full object-cover" />}
        <span className="flex min-w-0 flex-1 flex-col leading-tight" aria-hidden="true">
          <span className="text-[10px] uppercase tracking-[0.08em] text-sobre-oscuro">{label}</span>
          <span className="truncate text-sm font-semibold">
            {np.track} <span className="font-normal text-sobre-oscuro">· {np.artist}</span>
          </span>
        </span>
        {np.nowPlaying && <Equalizer height={16} />}
      </div>
    );
  }

  return (
    <div
      role="status"
      aria-label={sr}
      className="hidden min-h-12 max-w-[420px] items-center gap-3 rounded-full bg-tinta py-1.5 pl-1.5 pr-[18px] text-white md:flex"
    >
      {np.image && <img src={np.image} alt="" width={36} height={36} className="size-9 flex-none rounded-miniatura object-cover" />}
      <span className="flex min-w-0 flex-col leading-tight" aria-hidden="true">
        <span className="text-[11px] uppercase tracking-[0.08em] text-sobre-oscuro">{label}</span>
        <span className="truncate text-sm font-semibold">
          {np.track} <span className="font-normal text-sobre-oscuro">· {np.artist}</span>
        </span>
      </span>
      {np.nowPlaying && <Equalizer height={14} />}
    </div>
  );
}
