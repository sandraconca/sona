// «Obsesiones mensuales»: selector de mes, la portada en mosaico, el estado
// (en curso / pendiente / congelado), el aviso de empate en el puesto 30, las
// 30 canciones y el panel para crear la playlist en Spotify.
import Link from "next/link";

import { Artwork } from "@/components/artwork";
import { PlaylistActions } from "@/components/playlists/playlist-actions";
import { ScrollRow } from "@/components/scroll-row";
import { Bone, Loading } from "@/components/skeleton";
import { TruncText } from "@/components/trunc-text";
import { getMonthlyObsession } from "@/lib/data";
import { fmtInt } from "@/lib/format";
import { monthLabel, monthShort, stateLine, tieText } from "@/lib/playlists";
import type { MonthlyObsession, PlaylistMonth } from "@/lib/types";

const PANEL = "flex min-w-0 flex-col gap-4 rounded-[18px] bg-superficie p-4 md:rounded-panel md:p-6";
const chip = (on: boolean) =>
  `flex min-h-11 min-w-14 items-center justify-center gap-1 rounded-full px-3.5 text-sm no-underline ${
    on ? "bg-texto font-bold text-fondo" : "bg-elevado font-medium text-texto hover:bg-divisor"
  }`;

const href = (month: string) => `/playlists?m=${month.slice(0, 7)}`;

/** Años y, debajo, los meses del año del mes elegido. ✓ = playlist ya creada. */
function MonthPicker({ months, selected }: { months: PlaylistMonth[]; selected: string }) {
  const years = [...new Set(months.map((m) => m.month.slice(0, 4)))];
  const year = selected.slice(0, 4);
  const inYear = months.filter((m) => m.month.startsWith(year));
  return (
    <div className="flex flex-col gap-2.5">
      <ScrollRow label="Años (se desplaza en horizontal)" className="-mx-4 px-4 md:mx-0 md:px-0">
        <div role="group" aria-label="Año" className="flex w-max gap-1.5">
          {years.map((y) => {
            const target = months.filter((m) => m.month.startsWith(y)).at(-1)!.month;
            return (
              <Link key={y} href={href(y === year ? selected : target)} scroll={false} aria-current={y === year ? "true" : undefined} className={chip(y === year)}>
                {y}
              </Link>
            );
          })}
        </div>
      </ScrollRow>
      <ScrollRow label="Meses (se desplaza en horizontal)" className="-mx-4 px-4 md:mx-0 md:px-0">
        <div role="group" aria-label={`Meses de ${year}`} className="flex w-max gap-1.5">
          {inYear.map((m) => {
            const on = m.month === selected;
            const done = m.playlist_status === "complete";
            return (
              <Link
                key={m.month}
                href={href(m.month)}
                scroll={false}
                aria-current={on ? "true" : undefined}
                aria-label={`${monthLabel(m.month)}${done ? ", playlist creada" : !m.frozen ? ", aún sin congelar" : ""}`}
                className={`${chip(on)} ${!m.frozen && !on ? "text-texto-2" : ""}`}
              >
                {monthShort(m.month)}
                {done && <span aria-hidden="true">✓</span>}
              </Link>
            );
          })}
        </div>
      </ScrollRow>
    </div>
  );
}

function Mosaic({ o }: { o: MonthlyObsession }) {
  const tiles = [0, 1, 2, 3].map((i) => o.tracks[i] ?? null);
  return (
    <div
      role="img"
      aria-label={`Portadas de las 4 primeras: ${o.tracks.slice(0, 4).map((t) => t.name).join(", ")}`}
      className="grid size-[104px] flex-none grid-cols-2 grid-rows-2 gap-0.5 overflow-hidden rounded-[10px] shadow-[0_12px_32px_rgba(0,0,0,0.28)] md:size-[148px]"
    >
      {tiles.map((t, i) => t
        ? <Artwork key={i} src={t.cover} alt="" name={t.name} width={74} height={74} className="size-full" />
        : <span key={i} aria-hidden="true" className="bg-elevado" />)}
    </div>
  );
}

export async function Obsesiones({ selected, months, today, blocked }: {
  selected: string;
  months: PlaylistMonth[];
  today: string;
  blocked: boolean;
}) {
  const o = await getMonthlyObsession(selected, today);
  const tie = tieText(o.tie);
  const cut = o.tie?.cut_plays ?? null;
  const tieMatters = tie !== null;

  return (
    <div className="flex flex-col gap-4 md:gap-5">
      <MonthPicker months={months} selected={selected} />

      <div className="flex flex-wrap items-start gap-3 md:gap-4">
        <article aria-labelledby="mes-h" className={`${PANEL} flex-[1.5_1_520px]`}>
          <div className="flex items-center gap-4 md:gap-5">
            <Mosaic o={o} />
            <div className="flex min-w-0 flex-col gap-1.5">
              <span className="text-xs font-semibold uppercase tracking-[0.06em] text-texto-2">
                {o.state === "en_curso" ? "En curso" : o.state === "pendiente" ? "Pendiente de congelar" : "Congelada"}
              </span>
              <h3 id="mes-h" className="text-2xl font-bold leading-tight tracking-[-0.02em] md:text-[30px]">
                Obsesiones de {monthLabel(o.month)}
              </h3>
              <p className="text-[13px] leading-normal text-texto-2 md:text-sm">{stateLine(o)}</p>
            </div>
          </div>
          {tie && <p className="rounded-kpi bg-elevado px-3.5 py-3 text-[13px] leading-normal md:text-sm">{tie}</p>}

          {o.tracks.length === 0 ? (
            <p className="text-sm text-texto-2">Ese mes no tiene escuchas.</p>
          ) : (
            <ol className="m-0 flex list-none flex-col p-0">
              {o.tracks.map((t) => {
                const tied = tieMatters && t.plays === cut;
                return (
                  <li key={t.track_key} className="flex items-center gap-3 border-t border-divisor py-2.5">
                    <span className="w-6 flex-none text-right text-sm font-semibold tabular-nums text-texto-2">{t.rank}</span>
                    <Artwork src={t.cover} alt={`Portada de ${t.album_name ?? t.name}`} name={t.name} width={44} height={44} className="size-11 flex-none rounded-miniatura" />
                    <span className="flex min-w-0 flex-1 flex-col">
                      <TruncText text={t.name} className="text-[15px] font-semibold" />
                      <TruncText text={t.artist_name} className="text-[13px] text-texto-2" />
                      {!t.spotify_track_id && <span className="text-xs font-semibold">✕ Sin ID de Spotify: no se puede añadir</span>}
                    </span>
                    <span className="flex flex-none flex-col items-end text-right">
                      <span className="text-[13px] text-texto-2">
                        <span className="font-bold text-texto">{fmtInt(t.plays)}</span> {t.plays === 1 ? "escucha" : "escuchas"}
                      </span>
                      <span className="text-xs text-texto-2" title={tied ? "Empatada a escuchas en el corte: decide por minutos y por la escucha más reciente" : undefined}>
                        {fmtInt(t.minutes)} min{tied ? " · empate" : ""}
                      </span>
                    </span>
                  </li>
                );
              })}
            </ol>
          )}
        </article>

        <aside aria-label="Crear la playlist en Spotify" className={`${PANEL} flex-[1_1_320px] max-md:order-first md:sticky md:top-24`}>
          <div>
            <h3 className="text-[17px] font-bold tracking-[-0.02em] md:text-xl">En tu Spotify</h3>
            <p className="mt-1 text-[13px] leading-normal text-texto-2">
              Playlist privada con estas {o.tracks.length} canciones, en este orden. Nada se crea solo: solo cuando tú lo pidas.
            </p>
          </div>
          <PlaylistActions o={o} blocked={blocked} />
        </aside>
      </div>
    </div>
  );
}

export function ObsesionesSkeleton() {
  return (
    <Loading label="las obsesiones del mes">
      <div className="flex flex-col gap-4">
        <Bone className="h-11 w-full max-w-[640px] rounded-full" />
        <div className="flex flex-wrap gap-4">
          <Bone className="h-[640px] min-w-0 flex-[1.5_1_520px] rounded-panel" />
          <Bone className="h-[280px] min-w-0 flex-[1_1_320px] rounded-panel" />
        </div>
      </div>
    </Loading>
  );
}

