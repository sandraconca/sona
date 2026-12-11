"use client";

import { useEffect, useRef, useState, useTransition } from "react";
import { useRouter } from "next/navigation";

import { relativeTime } from "@/lib/format";
import { dataVersion, isStale, lastCheckedAt, SOURCE_ALERT_TITLE, sourceAlertText } from "@/lib/freshness";
import type { UpdatedAt } from "@/lib/types";

export function DataFreshness({ initial }: { initial: UpdatedAt }) {
  const router = useRouter();
  const [status, setStatus] = useState(initial);
  const [now, setNow] = useState<number | null>(null);
  const [unreachable, setUnreachable] = useState(false);
  const [, startTransition] = useTransition();
  const renderedVersion = useRef(dataVersion(initial));

  useEffect(() => {
    renderedVersion.current = dataVersion(initial);
  }, [initial]);

  useEffect(() => {
    let timer: ReturnType<typeof setInterval> | undefined;
    let controller: AbortController | undefined;
    let stopped = false;
    let unauthorized = false;

    const check = async () => {
      if (stopped || unauthorized || controller || document.visibilityState !== "visible") return;
      setNow(Date.now());
      controller = new AbortController();
      const current = controller;
      const timeout = setTimeout(() => current.abort(), 15_000);
      try {
        const response = await fetch("/api/sync-status", { cache: "no-store", signal: current.signal });
        if (response.status === 401 || response.status === 403) {
          unauthorized = true;
          startTransition(() => router.refresh());
          return;
        }
        if (!response.ok) throw new Error("Estado no disponible");
        const next: UpdatedAt = await response.json();
        if (stopped || document.visibilityState !== "visible") return;
        setStatus(next);
        setUnreachable(false);
        // Conserva filtros, scroll y estado local; repide Server Components.
        if (dataVersion(next) !== renderedVersion.current) {
          startTransition(() => router.refresh());
        }
      } catch {
        if (!stopped && document.visibilityState === "visible") setUnreachable(true);
      } finally {
        clearTimeout(timeout);
        controller = undefined;
      }
    };
    const stop = () => {
      clearInterval(timer);
      controller?.abort();
    };
    const resume = () => {
      clearInterval(timer);
      void check();
      timer = setInterval(() => void check(), 60_000);
    };
    const visibility = () => document.visibilityState === "visible" ? resume() : stop();
    if (document.visibilityState === "visible") resume();
    document.addEventListener("visibilitychange", visibility);
    window.addEventListener("online", resume);
    return () => {
      stopped = true;
      stop();
      document.removeEventListener("visibilitychange", visibility);
      window.removeEventListener("online", resume);
    };
  }, [router]);

  const at = lastCheckedAt(status);
  const stale = now !== null && isStale(status, now);
  const sourceAlert = sourceAlertText(status);
  return (
    <div className="text-xs leading-relaxed text-texto-2" role="status" aria-live="polite">
      {stale ? (
        <div className="rounded-xl bg-elevado px-4 py-3">
          <p className="font-semibold text-texto">Las estadísticas llevan más de 30 minutos sin sincronizarse.</p>
          <p>Las últimas escuchas pueden no aparecer todavía. Se mostrarán al recuperar la sincronización.</p>
        </div>
      ) : (
        <p>Estadísticas cada 15 min{at && now !== null ? ` · comprobadas ${relativeTime(at, new Date(now))}` : ""}</p>
      )}
      {sourceAlert && (
        <div className="mt-2 rounded-xl bg-elevado px-4 py-3">
          <p className="font-semibold text-texto">{SOURCE_ALERT_TITLE}</p>
          <p>
            {sourceAlert} Suele tardar unas horas en importarlas de Last.fm; si sigue así, revisa que
            Last.fm siga conectado en ListenBrainz.
          </p>
        </div>
      )}
      {unreachable && <p className="mt-1">No se ha podido comprobar la actualización. Volveremos a intentarlo automáticamente.</p>}
    </div>
  );
}
