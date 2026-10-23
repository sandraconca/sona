// "Escuchas por día": barras en HTML/CSS (sin librería de gráficos), el
// periodo elegido frente al anterior. La barra más alta, en acento fuerte.
// Día → por hora · Semana y mes → por día · Año → por mes.
import { Bone, Loading } from "@/components/skeleton";
import { getSeries } from "@/lib/data";
import { fmtInt } from "@/lib/format";
import { bucketLabel, isCurrent, peakSentence, seriesLegend } from "@/lib/period";
import type { PeriodKey } from "@/lib/types";

const TITLE: Record<PeriodKey, string> = {
  day: "Escuchas por hora", week: "Escuchas por día", month: "Escuchas por día", year: "Escuchas por mes",
};

export async function DailyBars({ period, anchor, today }: { period: PeriodKey; anchor: string; today: string }) {
  const series = await getSeries(period, anchor);
  const legend = seriesLegend(period, anchor, today);
  const max = Math.max(1, ...series.flatMap((b) => [b.cur_plays ?? 0, b.prev_plays]));
  const peak = series.reduce((a, b) => ((b.cur_plays ?? -1) > (a.cur_plays ?? -1) ? b : a), series[0]);
  const hasData = series.some((b) => (b.cur_plays ?? 0) > 0);
  const dense = series.length > 12; // días del mes u horas: barras más finas y menos etiquetas

  const summary = series
    .map((b) => `${bucketLabel(period, b.cur_start).long}: ${b.cur_plays ?? "sin datos aún"}`)
    .join(", ");

  return (
    <section aria-labelledby="dias-h" className="flex min-w-0 flex-[1_1_420px] flex-col gap-5 rounded-[22px] bg-white p-4 md:rounded-panel md:p-7">
      <div>
        <h2 id="dias-h" className="font-display text-base font-semibold tracking-[-0.02em] md:text-[22px]">{TITLE[period]}</h2>
        <p className="mt-1.5 text-[13px] text-tinta-2">
          {hasData && peak.cur_plays
            ? peakSentence(period, peak.cur_start, peak.cur_plays, !isCurrent(period, anchor, today))
            : "Todavía no hay escuchas en este periodo."}
        </p>
      </div>
      <div
        role="img"
        aria-label={`Gráfico de barras, ${legend.cur.toLowerCase()} frente a ${legend.prev.toLowerCase()}. ${summary}.`}
        className={`mt-auto flex h-[150px] items-end md:h-[214px] ${dense ? "gap-[3px]" : "gap-2.5"}`}
      >
        {series.map((b, i) => {
          const label = bucketLabel(period, b.cur_start);
          const curH = b.cur_plays === null ? 0 : Math.round((b.cur_plays / max) * 150);
          const prevH = Math.round((b.prev_plays / max) * 150);
          const showLabel = !dense || i % (period === "day" ? 3 : 5) === 0;
          return (
            <div key={b.bucket} className="flex min-w-0 flex-1 flex-col items-center gap-2">
              {!dense && <span className="text-xs text-tinta-2 max-md:hidden">{b.cur_plays ?? ""}</span>}
              <div className="flex h-[100px] w-full items-end justify-center gap-[3px] md:h-[156px]">
                <div
                  title={`${label.long} (${legend.prev.toLowerCase()}): ${fmtInt(b.prev_plays)} escuchas`}
                  className="w-[26%] max-w-2.5 rounded-t-md rounded-b-[2px] bg-barra-previa"
                  style={{ height: `${(prevH / 150) * 100}%` }}
                />
                <div
                  title={`${label.long}: ${b.cur_plays === null ? "aún no ha llegado" : `${fmtInt(b.cur_plays)} escuchas`}`}
                  className={`w-1/2 max-w-[30px] rounded-t-lg rounded-b-[2px] ${b === peak && hasData ? "bg-acento-fuerte" : "bg-acento"}`}
                  style={{ height: `${(curH / 150) * 100}%` }}
                />
              </div>
              <span className="h-4 text-[11px] font-bold md:text-[13px]">{showLabel ? label.short : ""}</span>
            </div>
          );
        })}
      </div>
      <div className="flex gap-4 text-xs text-tinta-2">
        <span className="flex items-center gap-1.5">
          <span aria-hidden="true" className="size-2.5 rounded-[3px] bg-acento" />
          {legend.cur}
        </span>
        <span className="flex items-center gap-1.5">
          <span aria-hidden="true" className="size-2.5 rounded-[3px] bg-barra-previa" />
          {legend.prev}
        </span>
      </div>
    </section>
  );
}

export function DailyBarsSkeleton() {
  return (
    <Loading label="las escuchas por día">
      <div className="flex min-h-[340px] min-w-0 flex-[1_1_420px] flex-col gap-5 rounded-panel bg-white p-7">
        <Bone className="h-5 w-44" />
        <Bone className="h-3 w-64" />
        <div className="mt-auto flex h-[156px] items-end gap-2.5">
          {[60, 80, 70, 90, 100, 75, 55].map((h, i) => (
            <div key={i} className="flex-1" style={{ height: `${h}%` }}>
              <Bone className="h-full w-full" />
            </div>
          ))}
        </div>
      </div>
    </Loading>
  );
}
