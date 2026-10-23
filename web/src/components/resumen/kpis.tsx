// Indicadores del periodo: cuatro tarjetas (radio 16 px) con la cifra grande
// y la variación frente al periodo anterior equivalente.
import { Bone, Loading } from "@/components/skeleton";
import { getKpis } from "@/lib/data";
import { deltaAbs, deltaPct, fmtInt, type Delta } from "@/lib/format";
import { comparisonLabel, prevPeriodLabel } from "@/lib/period";
import type { PeriodKey } from "@/lib/types";

const CARD = "flex flex-col gap-1 rounded-kpi bg-superficie p-3.5 md:gap-2 md:px-[22px] md:py-5";

export async function Kpis({ period, anchor, today }: { period: PeriodKey; anchor: string; today: string }) {
  const rows = await getKpis(period, anchor);
  const cur = rows.find((r) => r.periodo === "actual")!;
  const prev = rows.find((r) => r.periodo === "anterior")!;
  const prevLabel = prevPeriodLabel(period, anchor, today);
  const cmp = comparisonLabel(period, anchor, today); // versión completa, en el texto emergente

  const items: { label: string; value: string; prev: string; delta: Delta; note?: string }[] = [
    { label: "Escuchas", value: fmtInt(cur.plays), prev: fmtInt(prev.plays), delta: deltaPct(cur.plays, prev.plays) },
    {
      label: "Minutos",
      value: fmtInt(cur.minutes),
      prev: fmtInt(prev.minutes),
      delta: deltaPct(cur.minutes, prev.minutes),
      // Los minutos se estiman con la duración de cada canción; si falta, con medianas.
      note: cur.minutes_est_pct >= 1 ? `${fmtInt(cur.minutes_est_pct)} % estimado` : undefined,
    },
    { label: "Artistas", value: fmtInt(cur.artists), prev: fmtInt(prev.artists), delta: deltaPct(cur.artists, prev.artists) },
    { label: "Descubrimientos", value: fmtInt(cur.discoveries), prev: fmtInt(prev.discoveries), delta: deltaAbs(cur.discoveries, prev.discoveries) },
  ];

  return (
    <section
      aria-label="Indicadores del periodo"
      className="grid grid-cols-2 gap-2.5 md:grid-cols-[repeat(auto-fit,minmax(210px,1fr))] md:gap-4"
    >
      {items.map((k) => (
        <div key={k.label} className={CARD}>
          <span className="text-xs font-medium text-texto-2 md:text-[13px]">{k.label}</span>
          <span className="text-[26px] font-bold leading-[1.1] tracking-[-0.03em] md:text-[38px] md:leading-[1.05]">{k.value}</span>
          <span title={cmp} className="text-xs text-texto-2 md:text-[13px]">
            <span className="font-semibold text-texto" aria-hidden="true">{k.delta.text}</span>
            <span className="sr-only">{k.delta.sr}</span>
            {/* Escritorio: "· 573 la semana anterior"; móvil: "vs. 573" */}
            <span className="max-md:hidden"> · {k.prev} {prevLabel}</span>
            <span className="md:hidden"> vs. {k.prev}</span>
            {k.note && <span className="block text-[11px] md:text-xs">{k.note}</span>}
          </span>
        </div>
      ))}
    </section>
  );
}

export function KpisSkeleton() {
  return (
    <Loading label="los indicadores">
      <div className="grid grid-cols-2 gap-2.5 md:grid-cols-4 md:gap-4">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className={CARD}>
            <Bone className="h-3 w-24" />
            <Bone className="h-8 w-28 md:h-10" />
            <Bone className="h-3 w-36" />
          </div>
        ))}
      </div>
    </Loading>
  );
}
