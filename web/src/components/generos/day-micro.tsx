// "Tu día en géneros" (el reparto por grupo en cada una de las 4 franjas del
// Reloj, con la barra apilada accesible) y "Microgéneros" (etiquetas de
// Last.fm de lo que escuchaste, con su movimiento ▲ ▼ = NUEVO).
import { Bone, Loading } from "@/components/skeleton";
import { StackedBar } from "@/components/stacked-bar";
import { getGenreFranjas, getMicrogenres } from "@/lib/data";
import { fmtInt } from "@/lib/format";
import type { GenreGroup } from "@/lib/genres";
import { dayHeadline, franjaShares, microMove } from "@/lib/generos";
import type { GenrePeriod } from "@/lib/types";

const PANEL = "flex min-w-0 flex-col gap-4 rounded-[18px] bg-superficie p-4 md:rounded-panel md:p-6";

export async function DayGenres({ period, anchor, selected, periodLabel }: {
  period: GenrePeriod; anchor: string; selected: GenreGroup; periodLabel: string;
}) {
  const franjas = franjaShares(await getGenreFranjas(period, anchor));
  return (
    <section aria-labelledby="dia-h" className={`${PANEL} flex-[1.3_1_520px]`}>
      <div>
        <h2 id="dia-h" className="text-[17px] font-bold tracking-[-0.02em] md:text-[22px]">Tu día en géneros</h2>
        <p className="mt-1 text-[13px] text-texto-2 md:text-sm">{dayHeadline(franjas)}</p>
      </div>
      {franjas.map((f) => (
        <div key={f.n} className="flex items-center gap-3 md:gap-3.5">
          <span className="flex w-[86px] flex-none flex-col gap-0.5 md:w-[108px]">
            <span className="text-sm font-semibold">{f.name}</span>
            <span className="text-xs text-texto-2">{f.hours}<span className="max-md:hidden"> · {fmtInt(f.total)}</span></span>
          </span>
          <div className="min-w-0 flex-1">
            {f.total > 0 ? (
              <StackedBar
                segments={f.shares.map((s) => ({ key: s.key, pct: s.pct }))}
                label={`${f.name}, ${f.total} escuchas`}
                height={26}
                minLabel={12}
                dimOthersThan={selected}
              />
            ) : (
              <span className="flex h-[26px] items-center rounded-[7px] border border-dashed border-eje px-3 text-[13px] text-texto-2">
                Sin escuchas {periodLabel}
              </span>
            )}
          </div>
        </div>
      ))}
      <p className="text-xs text-texto-2">
        Las mismas franjas que el Reloj<span className="max-md:hidden">. La cifra junto a cada una son sus escuchas</span>.
      </p>
    </section>
  );
}

export async function Microgenres({ period, anchor, hasPrev, prevLabel }: {
  period: GenrePeriod; anchor: string; hasPrev: boolean; prevLabel: string | null;
}) {
  const tags = await getMicrogenres(period, anchor);
  return (
    <section aria-labelledby="tags-h" className={`${PANEL} flex-[1_1_400px]`}>
      <div>
        <h2 id="tags-h" className="text-[17px] font-bold tracking-[-0.02em] md:text-[22px]">Microgéneros</h2>
        <p className="mt-1 text-[13px] text-texto-2 md:text-sm">
          Etiquetas de Last.fm de lo que escuchaste (las 3 principales de cada artista)
          {hasPrev && prevLabel ? `, con su movimiento frente al periodo anterior (${prevLabel})` : ""}.
        </p>
      </div>
      {tags.length === 0 ? (
        <p className="text-sm text-texto-2">Sin etiquetas en este periodo.</p>
      ) : (
        <ol className="m-0 flex list-none flex-wrap gap-2 p-0">
          {tags.map((t, i) => {
            const mv = hasPrev ? microMove(t.rank, t.prev_rank) : null;
            return (
              <li
                key={t.name}
                title={`${t.name} · ${fmtInt(t.plays)} escuchas${mv ? ` · ${mv.title}` : ""}`}
                className="flex items-center gap-2 rounded-full bg-elevado px-3 py-2"
              >
                <span className={`font-semibold ${i < 3 ? "text-[17px]" : i < 7 ? "text-[15px]" : "text-sm"}`}>{t.name}</span>
                <span className="text-xs text-texto-2">{fmtInt(t.plays)}</span>
                {mv && (
                  <span className={`text-[11px] font-bold ${mv.symbol === "NUEVO" ? "text-acento-texto" : "text-texto-2"}`}>
                    <span aria-hidden="true">{mv.symbol}</span>
                    <span className="sr-only">{mv.title}</span>
                  </span>
                )}
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}

export function DayMicroSkeleton() {
  return (
    <Loading label="tu día en géneros">
      <div className="flex flex-wrap gap-3 md:gap-4">
        <Bone className="h-[320px] min-w-0 flex-[1.3_1_520px] rounded-panel" />
        <Bone className="h-[320px] min-w-0 flex-[1_1_400px] rounded-panel" />
      </div>
    </Loading>
  );
}
