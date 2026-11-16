"use client";
// Botón compacto y diálogo de acciones de una playlist (mensual o de una era):
// * Cualquier mes con canciones: «Guardar en Spotify»; si ya existe,
//   «Guardar cambios» sustituye el contenido de ESA playlist (con confirmación).
//   El mes actual usa la selección actual; tras el congelado usa la definitiva.
//   Las eras nunca se congelan: siempre se guarda su selección de ahora.
//   Si falta algún ID de Spotify o
//   Spotify rechaza alguna canción, se enseña la lista y la única forma de
//   seguir es crearla SIN esas canciones, a sabiendas (otro botón explícito).
// * Playlist creada a medias (Spotify falló al añadir canciones): «Completar
//   la playlist», que rellena la MISMA.
// * Playlist completa: guardar cambios y enlace para abrirla en Spotify.
// Las peticiones las atiende el servicio de ingesta; aquí se consulta su
// estado cada segundo hasta que termina y luego se recarga la página.

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, useTransition } from "react";

import { readPlaylistJob, requestPlaylistJob } from "@/app/(app)/playlists/actions";
import { madridDate, madridDateTime, reasonText } from "@/lib/playlists";
import type { PlaylistJob, PlaylistKind, PlaylistSelection, SongProblem } from "@/lib/types";

/** Qué playlist es: tipo, periodo (mes o inicio de la era), nombre y si su selección aún puede cambiar. */
export type PlaylistTarget = { kind: PlaylistKind; period: string; name: string; changing: boolean };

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

export function PlaylistActions({ o, target, blocked }: {
  o: PlaylistSelection;
  target: PlaylistTarget;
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
        if (j.status === "done" && j.result && "status" in j.result && j.result.status === "complete") dialog.current?.close();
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
      const r = await requestPlaylistJob(target.kind, target.period, action, allowIncomplete);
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
  const currentKeys = new Set(o.tracks.map((t) => t.track_key));
  const problems = (jobResult?.status === "blocked" || job?.action === "check"
    ? jobResult?.problems ?? []
    // Los «sin ID» de una comprobación antigua no cuentan: el ID se mira ahora (puede haber llegado después)
    : [...missing, ...((checked ?? []).filter((p) => p.reason !== "sin_id" && !missing.some((m) => m.track_key === p.track_key)))])
    .filter((p) => currentKeys.has(p.track_key));

  const p = o.playlist;
  const updating = !!p?.playlist_id;
  const partial = updating && p?.status !== "complete";
  const usable = total - problems.length;

  return (
    <div aria-busy={busy} className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
      <button type="button" disabled={busy || blocked || total === 0} className={`${PRIMARY} flex-1 whitespace-nowrap`}
        onClick={() => {
          if (problems.length === 0) setConfirm({ allowIncomplete: false, count: total });
          dialog.current?.showModal();
        }}>
        {busy ? "Guardando…" : partial ? "Completar la playlist" : problems.length > 0 ? `Revisar ${problems.length} ${problems.length === 1 ? "canción" : "canciones"}` : updating ? "Guardar cambios" : "Guardar en Spotify"}
      </button>
      {p?.url && <a href={p.url} target="_blank" rel="noopener noreferrer" className={`${SECONDARY} flex-1 whitespace-nowrap`}>Abrir en Spotify <span className="sr-only">(otra pestaña)</span></a>}
      </div>
      {p?.status === "complete" && <p aria-live="polite" className="text-xs text-texto-2">Último guardado: {madridDateTime(p.updated_at)}.</p>}
      {p?.status === "complete" && p.excluded.length > 0 && <details className="text-[13px]"><summary className="flex min-h-11 cursor-pointer items-center">Guardada con {p.tracks_added} canciones</summary><Problems items={p.excluded} title="En el último guardado se omitieron:" /></details>}
      <dialog ref={dialog} aria-label={updating ? "Guardar cambios en Spotify" : "Guardar playlist privada en Spotify"}
        onClick={(event) => {
          const rect = event.currentTarget.getBoundingClientRect();
          if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) event.currentTarget.close();
        }}
        className="fixed inset-0 m-auto max-h-[calc(100dvh-32px)] w-[440px] max-w-[calc(100vw-32px)] overflow-y-auto rounded-panel border border-divisor bg-superficie p-5 text-texto shadow-[0_24px_60px_rgba(0,0,0,0.4)] backdrop:bg-black/45 md:p-6">
      <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-3">
        <h4 className="text-lg font-bold">{updating ? "Guardar cambios" : "Guardar en Spotify"}</h4>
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
            Se {updating ? "actualizará" : "guardará"} <span className="font-semibold">«{target.name}»</span>,
            {/* una ya creada puede haberse hecho pública en Spotify: «privada» solo al crearla */}
            {updating ? " " : <> playlist <span className="font-semibold">privada</span>, </>}con {confirm.count} canciones
            {confirm.allowIncomplete ? total - confirm.count === 1 ? ", sin la canción indicada" : `, sin las ${total - confirm.count} canciones indicadas` : ""}.
          </p>
          {updating && <p className="text-sm leading-normal text-texto-2">Se sustituirán las canciones y su orden en la misma playlist. Conservará su enlace de Spotify.</p>}
          {target.changing && <p className="text-sm leading-normal text-texto-2">La selección aún puede cambiar. Vuelve a pulsar «Guardar cambios» cuando quieras actualizarla; no se actualiza sola.</p>}
          <button type="button" disabled={busy || blocked} onClick={() => send("create", confirm.allowIncomplete)} className={`${PRIMARY} w-full`}>
            {updating ? "Guardar cambios ahora" : "Guardar ahora"}
          </button>
          <button type="button" onClick={() => { setConfirm(null); dialog.current?.close(); }} className={`${SECONDARY} w-full`}>Cancelar</button>
        </div>
      ) : problems.length === 0 ? (
        <button type="button" disabled={busy || blocked} onClick={() => setConfirm({ allowIncomplete: false, count: total })} className={`${PRIMARY} w-full`}>
          {updating ? "Guardar cambios" : "Guardar playlist privada en Spotify"}
        </button>
      ) : (
        usable > 0 && (
          <button type="button" disabled={busy || blocked} onClick={() => setConfirm({ allowIncomplete: true, count: usable })} className={`${SECONDARY} w-full`}>
            Guardar sin {problems.length === 1 ? "ella" : "ellas"} ({usable} canciones)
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
            : "Antes de guardar se comprueban otra vez las canciones en Spotify."}
      </p>
      </div>
      </dialog>
    </div>
  );
}
