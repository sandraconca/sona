"use client";
// Botón compacto y diálogo de acciones de «Obsesiones mensuales»:
// * Mes congelado sin playlist: «Comprobar en Spotify» y «Crear playlist
//   privada» (con un paso de confirmación). Si falta algún ID de Spotify o
//   Spotify rechaza alguna canción, se enseña la lista y la única forma de
//   seguir es crearla SIN esas canciones, a sabiendas (otro botón explícito).
// * Playlist creada a medias (Spotify falló al añadir canciones): «Completar
//   la playlist», que rellena la MISMA.
// * Playlist completa: enlace para abrirla en Spotify.
// Las peticiones las atiende el servicio de ingesta; aquí se consulta su
// estado cada segundo hasta que termina y luego se recarga la página.

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, useTransition } from "react";

import { readPlaylistJob, requestPlaylistJob } from "@/app/(app)/playlists/actions";
import { madridDate, playlistAvailableDate, playlistName, reasonText } from "@/lib/playlists";
import type { MonthlyObsession, PlaylistJob, SongProblem } from "@/lib/types";

const BTN = "flex min-h-11 items-center justify-center rounded-full px-5 text-sm font-semibold no-underline disabled:opacity-50";
const PRIMARY = `${BTN} bg-boton text-white`;
const SECONDARY = `${BTN} bg-elevado text-texto`;
const POLL_MS = 1000;
const MAX_WAIT_MS = 120_000;

function Problems({ items, title }: { items: SongProblem[]; title: string }) {
  return (
    <div role="alert" className="flex flex-col gap-2 rounded-kpi bg-elevado p-3.5">
      <p className="text-sm font-semibold">{title}</p>
      <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
        {items.map((p) => (
          <li key={p.track_key} className="text-[13px] leading-snug">
            <span className="font-semibold">{p.rank}. {p.name}</span>
            <span className="text-texto-2"> · {p.artist} · </span>
            <span className="font-semibold">✕ {reasonText(p.reason)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function PlaylistActions({ o, blocked }: {
  o: MonthlyObsession;
  blocked: boolean;              // falta la autorización de Spotify: no se puede pedir nada
}) {
  const router = useRouter();
  const [jobId, setJobId] = useState<number | null>(o.active_job?.id ?? null);
  const [job, setJob] = useState<PlaylistJob | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<null | { allowIncomplete: boolean; count: number }>(null);
  const [pending, startTransition] = useTransition();
  const dialog = useRef<HTMLDialogElement>(null);

  // Mientras hay una petición en marcha, se pregunta su estado cada segundo
  useEffect(() => {
    if (jobId === null) return;
    const started = Date.now();
    let stop = false;
    const tick = async () => {
      const j = await readPlaylistJob(jobId);
      if (stop) return;
      if (j && (j.status === "done" || j.status === "failed")) {
        setJob(j);
        setJobId(null);
        router.refresh();
        return;
      }
      if (Date.now() - started > MAX_WAIT_MS) {
        setError("El servicio no ha respondido a tiempo. Vuelve a intentarlo en unos minutos.");
        setJobId(null);
        return;
      }
      setTimeout(tick, POLL_MS);
    };
    const t = setTimeout(tick, POLL_MS);
    return () => { stop = true; clearTimeout(t); };
  }, [jobId, router]);

  const send = (action: "check" | "create", allowIncomplete = false) => {
    setError(null);
    setJob(null);
    setConfirm(null);
    startTransition(async () => {
      const r = await requestPlaylistJob(o.month, action, allowIncomplete);
      if (r.error) setError(r.error);
      else if (r.jobId) setJobId(r.jobId);
    });
  };

  const busy = pending || jobId !== null;
  const total = o.tracks.length;

  // Problemas conocidos: canciones sin ID ahora mismo y, si la hay, la última comprobación en Spotify
  const missing: SongProblem[] = o.tracks.filter((t) => !t.spotify_track_id)
    .map((t) => ({ rank: t.rank, track_key: t.track_key, name: t.name, artist: t.artist_name, reason: "sin_id" }));
  const jobResult = job?.result as { problems?: SongProblem[]; status?: string } | null | undefined;
  const checked = jobResult?.problems ?? (o.last_check?.result.problems ?? null);
  const problems = jobResult?.status === "blocked" || job?.action === "check"
    ? jobResult?.problems ?? []
    // Los «sin ID» de una comprobación antigua no cuentan: el ID se mira ahora (puede haber llegado después)
    : [...missing, ...((checked ?? []).filter((p) => p.reason !== "sin_id" && !missing.some((m) => m.track_key === p.track_key)))];

  // ---- Estados que no permiten crear -------------------------------------
  if (o.state !== "congelado") {
    return (
      <button type="button" disabled className={`${SECONDARY} w-full whitespace-nowrap border border-dashed border-eje`}>
        Se podrá crear el {playlistAvailableDate(o.freeze_at)}
      </button>
    );
  }

  const p = o.playlist;
  if (p?.status === "complete") {
    return (
      <div className="flex flex-col gap-2">
        {p.url && (
          <a href={p.url} target="_blank" rel="noopener noreferrer" className={`${SECONDARY} whitespace-nowrap`}>
            <span aria-hidden="true" className="mr-2">▶</span> Abrir en Spotify <span className="sr-only">(se abre en otra pestaña)</span>
          </a>
        )}
        {p.excluded.length > 0 && <details className="text-[13px]"><summary className="flex min-h-11 cursor-pointer items-center">Creada con {p.tracks_added} canciones</summary><Problems items={p.excluded} title="Se creó sin estas canciones:" /></details>}
      </div>
    );
  }

  const partial = !!p?.playlist_id;   // creada en Spotify, pero sin todas sus canciones
  const usable = total - problems.length;

  return (
    <div aria-busy={busy}>
      <button type="button" disabled={busy || blocked} className={`${PRIMARY} w-full whitespace-nowrap`}
        onClick={() => {
          if (problems.length === 0) setConfirm({ allowIncomplete: false, count: total });
          dialog.current?.showModal();
        }}>
        {busy ? "Hablando con Spotify…" : partial ? "Completar la playlist" : problems.length > 0 ? `Revisar ${problems.length} ${problems.length === 1 ? "canción" : "canciones"}` : "Crear en Spotify"}
      </button>
      <dialog ref={dialog} aria-label={partial ? "Completar la playlist" : "Crear playlist privada en Spotify"}
        onClick={(event) => {
          const rect = event.currentTarget.getBoundingClientRect();
          if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) event.currentTarget.close();
        }}
        className="fixed inset-0 m-auto max-h-[calc(100dvh-32px)] w-[440px] max-w-[calc(100vw-32px)] overflow-y-auto rounded-panel border border-divisor bg-superficie p-5 text-texto shadow-[0_24px_60px_rgba(0,0,0,0.4)] backdrop:bg-black/45 md:p-6">
      <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-3">
        <h4 className="text-lg font-bold">{partial ? "Completar la playlist" : "Crear en Spotify"}</h4>
        <button type="button" aria-label="Cerrar confirmación" onClick={() => dialog.current?.close()} className="flex size-11 flex-none items-center justify-center rounded-full bg-elevado text-xl">×</button>
      </div>
      {partial && (
        <p role="alert" className="text-sm leading-normal">
          <span className="font-semibold">La playlist ya existe en tu Spotify, pero no se pudieron añadir las canciones.</span>{" "}
          <span className="text-texto-2">Al completarla se rellena esa misma; no se crea otra.</span>
        </p>
      )}

      {problems.length > 0 && (
        <Problems
          items={problems}
          title={`${problems.length} de las ${total} canciones no se ${problems.length === 1 ? "puede" : "pueden"} añadir:`}
        />
      )}
      {job?.action === "check" && job.status === "done" && problems.length === 0 && (
        <p role="status" className="text-sm font-semibold">✓ Comprobadas en Spotify: las {total} están disponibles.</p>
      )}
      {(error || job?.status === "failed") && (
        <p role="alert" className="text-sm font-semibold">{error ?? job?.error}</p>
      )}

      {confirm ? (
        <div className="flex flex-col gap-2.5 rounded-kpi bg-elevado p-3.5">
          <p className="text-sm leading-normal">
            Se {partial ? "completará" : "creará"} <span className="font-semibold">«{playlistName(o.month)}»</span> como
            playlist <span className="font-semibold">privada</span> en tu Spotify con {confirm.count} canciones
            {confirm.allowIncomplete ? total - confirm.count === 1 ? ", sin la canción indicada" : `, sin las ${total - confirm.count} canciones indicadas` : ""}.
          </p>
          <button type="button" disabled={busy || blocked} onClick={() => send("create", confirm.allowIncomplete)} className={`${PRIMARY} w-full`}>
            {partial ? "Completar ahora" : "Crear ahora"}
          </button>
          <button type="button" onClick={() => { setConfirm(null); dialog.current?.close(); }} className={`${SECONDARY} w-full`}>Cancelar</button>
        </div>
      ) : problems.length === 0 ? (
        <button type="button" disabled={busy || blocked} onClick={() => setConfirm({ allowIncomplete: false, count: total })} className={`${PRIMARY} w-full`}>
          {partial ? "Completar la playlist" : "Crear playlist privada en Spotify"}
        </button>
      ) : (
        usable > 0 && (
          <button type="button" disabled={busy || blocked} onClick={() => setConfirm({ allowIncomplete: true, count: usable })} className={`${SECONDARY} w-full`}>
            {partial ? "Completar" : "Crear"} sin {problems.length === 1 ? "ella" : "ellas"} ({usable} canciones)
          </button>
        )
      )}

      <button type="button" disabled={busy || blocked} onClick={() => send("check")} className={`${SECONDARY} w-full`}>
        {checked === null ? "Comprobar en Spotify" : "Volver a comprobar en Spotify"}
      </button>

      <p aria-live="polite" className="min-h-5 text-[13px] text-texto-2">
        {busy
          ? job === null && jobId !== null
            ? "Hablando con Spotify… (unos 20 segundos: se comprueba canción a canción)"
            : "Enviando…"
          : o.last_check && !job
            ? `Última comprobación: ${madridDate(o.last_check.finished_at)}.`
            : "Antes de crearla se comprueban otra vez las canciones en Spotify."}
      </p>
      </div>
      </dialog>
    </div>
  );
}
