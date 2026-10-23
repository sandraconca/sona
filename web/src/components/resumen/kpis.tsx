// Indicadores del periodo: sin tarjeta, sobre el fondo, con filete superior
// de 2 px, cifra grande y variación frente al periodo anterior equivalente.
import { Bone, Loading } from "@/components/skeleton";
import { getKpis } from "@/lib/data";
import { deltaAbs, deltaPct, fmtInt, type Delta } from "@/lib/format";
import { comparisonLabel } from "@/lib/period";
import type { PeriodKey } from "@/lib/types";

export async function Kpis({ period, anchor, today }: { period: PeriodKey; anchor: string; today: string }) {
  const rows = await getKpis(period, anchor);
  const cur = rows.find((r) => r.periodo === "actual")!;
  const prev = rows.find((r) => r.periodo === "anterior")!;
  const cmp = comparisonLabel(period, anchor, today);

  const items: { label: string; value: string; delta: Delta; note?: string }[] = [
    { label: "Escuchas", value: fmtInt(cur.plays), delta: deltaPct(cur.plays, prev.plays) },
    {
      label: "Minutos",
      value: fmtInt(cur.minutes),
      delta: deltaPct(cur.minutes, prev.minutes),
      // Los minutos se estiman con la duración de cada canción; si falta, con medianas.
      note: cur.minutes_est_pct >= 1 ? `${fmtInt(cur.minutes_est_pct)} % estimado` : undefined,
    },
    { label: "Artistas", value: fmtInt(cur.artists), delta: deltaPct(cur.artists, prev.artists) },
    { label: "Descubrimientos", value: fmtInt(cur.discoveries), delta: deltaAbs(cur.discoveries, prev.discoveries) },
  ];

  return (
    <section aria-label="Indicadores del periodo" className="grid grid-cols-2 gap-x-[18px] gap-y-3.5 md:grid-cols-[repeat(auto-fit,minmax(210px,1fr))] md:gap-7">
      {items.map((k) => (
        <div key={k.label} className="flex flex-col gap-1 border-t-2 border-tinta pt-2 md:gap-2 md:pt-3.5">
          <span className="text-[11px] font-semibold uppercase tracking-[0.08em] text-tinta-2 md:text-xs md:tracking-[0.1em]">
            {k.label}
          </span>
          <span className="font-display text-4xl font-medium leading-none tracking-[-0.045em] md:text-[58px]">{k.value}</span>
          <span className="text-xs text-tinta-2 md:text-[13px]">
            <span className="font-bold text-tinta" aria-hidden="true">{k.delta.text}</span>
            <span className="sr-only">{k.delta.sr}</span> <span className="max-md:hidden">{cmp}</span>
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
      <div className="grid grid-cols-2 gap-x-[18px] gap-y-3.5 md:grid-cols-4 md:gap-7">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="flex flex-col gap-2 border-t-2 border-tinta/20 pt-3.5">
            <Bone className="h-3 w-24" />
            <Bone className="h-10 w-28 md:h-14" />
            <Bone className="h-3 w-36" />
          </div>
        ))}
      </div>
    </Loading>
  );
}
