// "Tus obsesiones, semana a semana / mes a mes": las 12 últimas en una fila
// que se desliza en horizontal, con su estado (símbolo + texto).
import Link from "next/link";

import { Artwork } from "@/components/artwork";
import { ScrollRow } from "@/components/scroll-row";
import { Bone, Loading } from "@/components/skeleton";
import { TruncText } from "@/components/trunc-text";
import { artistAlt } from "@/lib/images";
import { getObsessionHistory } from "@/lib/data";
import { fmtInt } from "@/lib/format";
import { shortDay, shortMonth } from "@/lib/obsession";
import type { ObsessionEntity } from "@/lib/types";

const STATUS = {
  vivo: { text: "● Sigue sonando", cls: "text-texto" },
  olvido: { text: "○ Olvidada", cls: "text-texto-2" },
  vuelta: { text: "↺ Ha vuelto", cls: "text-texto" },
} as const;

const GROUP = "flex rounded-full bg-elevado p-[3px]";
const pill = (on: boolean) =>
  `flex min-h-[38px] items-center rounded-full px-4 text-[13px] no-underline ${
    on ? "bg-segmento-activo font-semibold text-texto shadow-[var(--segmento-sombra)]" : "font-medium text-texto-2 hover:text-texto"
  }`;

export async function ObsessionHistory({ kind, by, today, hrefWith }: {
  kind: ObsessionEntity;
  by: "week" | "month";
  today: string;
  hrefWith: (changes: Record<string, string | null>) => string;
}) {
  const items = await getObsessionHistory(kind, by, today);
  const alive = items.filter((i) => i.status === "vivo").length;
  const back = items.filter((i) => i.status === "vuelta").length;
  const year = Number(today.slice(0, 4));
  const round = kind === "artist";

  return (
    <section aria-labelledby="hist-h" className="flex flex-col gap-3 md:gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="hist-h" className="text-xl font-bold tracking-[-0.02em] md:text-[28px] md:tracking-[-0.025em]">
            Tus obsesiones, {by === "month" ? "mes a mes" : "semana a semana"}
          </h2>
          {items.length > 0 && (
            <p className="mt-1 text-[13px] text-texto-2 md:text-sm">
              De las {items.length} últimas, <span className="font-bold text-texto">{alive} siguen sonando</span>
              {back > 0 ? ` y ${back} ${back === 1 ? "ha vuelto" : "han vuelto"} después de olvidarlas` : ""}.
            </p>
          )}
        </div>
        <div role="group" aria-label="Agrupar obsesiones" className={GROUP}>
          <Link href={hrefWith({ h: "semana" })} aria-current={by === "week" ? "true" : undefined} className={pill(by === "week")}>Por semana</Link>
          <Link href={hrefWith({ h: null })} aria-current={by === "month" ? "true" : undefined} className={pill(by === "month")}>Por mes</Link>
        </div>
      </div>
      {/* Fila deslizable (tabIndex: también con el teclado) */}
      <ScrollRow label="Obsesiones anteriores (se desplaza en horizontal)" className="-mx-4 px-4 pb-1.5 md:mx-0 md:px-0">
        <ol className="m-0 flex w-max list-none gap-3 p-0 md:gap-3.5">
          {items.map((h) => {
            const st = STATUS[h.status];
            const badge = by === "month" ? shortMonth(h.period_start, year) : `sem. ${shortDay(h.period_start)}`;
            return (
              <li key={h.period_start} className="flex w-[136px] flex-none flex-col gap-2 md:w-[168px]">
                <div className="relative">
                  <Artwork
                    src={h.image_md ?? h.image}
                    alt={round ? artistAlt(h.name, h.image_md ?? h.image) : `Portada de ${h.album_name ?? h.name}`}
                    name={h.name}
                    width={168}
                    height={168}
                    className={`block size-[136px] md:size-[168px] ${round ? "rounded-full" : "rounded-xl"} ${h.status === "olvido" ? "opacity-55" : ""}`}
                  />
                  <span className="absolute left-2 top-2 rounded-full bg-insignia px-2.5 py-1 text-xs font-bold text-white backdrop-blur-md">{badge}</span>
                </div>
                <span className="flex min-w-0 flex-col gap-0.5">
                  <TruncText text={h.name} className="text-[15px] font-semibold" />
                  <TruncText
                    text={`${h.artist_name ? `${h.artist_name} · ` : ""}${fmtInt(h.plays_7d)} en su semana`}
                    className="text-[13px] text-texto-2"
                  />
                </span>
                <span className={`text-xs font-bold ${st.cls}`}>{st.text}</span>
              </li>
            );
          })}
        </ol>
      </ScrollRow>
    </section>
  );
}

export function ObsessionHistorySkeleton() {
  return (
    <Loading label="el historial de obsesiones">
      <div className="flex flex-col gap-4">
        <Bone className="h-8 w-72" />
        <div className="flex gap-3.5 overflow-hidden">
          {[0, 1, 2, 3, 4, 5].map((i) => <Bone key={i} className="size-[136px] flex-none md:size-[168px]" />)}
        </div>
      </div>
    </Loading>
  );
}
