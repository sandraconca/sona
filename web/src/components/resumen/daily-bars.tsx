// "Escuchas por día": barras emparejadas en HTML/CSS (sin librería de
// gráficos). En cada casilla, el periodo elegido (acento) y el anterior
// (gris), del mismo ancho y con su cifra encima. El máximo, resaltado.
// Día → por hora · Semana y mes → por día · Año → por mes.
import { Bone, Loading } from "@/components/skeleton";
import { getSeries } from "@/lib/data";
import { fmtInt } from "@/lib/format";
import { bucketLabel, isCurrent, peakSentence, seriesLegend } from "@/lib/period";
import type { PeriodKey } from "@/lib/types";

const TITLE: Record<PeriodKey, string> = {
  day: "Escuchas por hora", week: "Escuchas por día", month: "Escuchas por día", year: "Escuchas por mes",
};

const PANEL = "flex flex-col gap-2.5 rounded-[18px] bg-superficie px-4 py-3.5 md:gap-3.5 md:rounded-panel md:px-6 md:pb-4 md:pt-6";

function Legend({ cur, prev }: { cur: string; prev: string }) {
  return (
    <div className="flex gap-2.5 text-[11px] text-texto-2 md:gap-[18px] md:text-[13px]">
      <span className="flex items-center gap-1 md:gap-2">
        <span aria-hidden="true" className="size-[9px] rounded-[2px] bg-acento md:size-3 md:rounded-[3px]" />
        {cur}
      </span>
      <span className="flex items-center gap-1 md:gap-2">
        <span aria-hidden="true" className="size-[9px] rounded-[2px] bg-barra-previa md:size-3 md:rounded-[3px]" />
        {prev}
      </span>
    </div>
  );
}

export async function DailyBars({ period, anchor, today }: { period: PeriodKey; anchor: string; today: string }) {
  const series = await getSeries(period, anchor);
  const legend = seriesLegend(period, anchor, today);
  const max = Math.max(1, ...series.flatMap((b) => [b.cur_plays ?? 0, b.prev_plays]));
  const peak = series.reduce((a, b) => ((b.cur_plays ?? -1) > (a.cur_plays ?? -1) ? b : a), series[0]);
  const hasData = series.some((b) => (b.cur_plays ?? 0) > 0);
  // Muchas casillas (horas del día, días del mes): barras más juntas, cifras
  // más pequeñas y, en el mes, solo la del periodo actual (la anterior queda
  // en el texto emergente y en la descripción accesible).
  const dense = series.length > 12;
  const veryDense = series.length > 24;

  const summary = series
    .map((b) => `${bucketLabel(period, b.cur_start).long}: ${b.cur_plays ?? "sin datos aún"} frente a ${b.prev_plays}`)
    .join(", ");

  return (
    <section aria-labelledby="dias-h" className={PANEL}>
      <div className="flex flex-wrap items-baseline justify-between gap-3 md:items-start">
        <div>
          <h2 id="dias-h" className="text-[17px] font-bold tracking-[-0.02em] md:text-[22px]">{TITLE[period]}</h2>
          <p className="mt-1 text-sm text-texto-2 max-md:hidden">
            {hasData && peak.cur_plays
              ? peakSentence(period, peak.cur_start, peak.cur_plays, !isCurrent(period, anchor, today))
              : "Todavía no hay escuchas en este periodo."}
          </p>
        </div>
        <Legend cur={legend.cur} prev={legend.prev} />
      </div>

      <div
        role="img"
        aria-label={`Gráfico de barras, ${legend.cur.toLowerCase()} frente a ${legend.prev.toLowerCase()}. ${summary}.`}
        className={`flex h-20 items-end border-b border-eje md:h-[230px] md:px-1 md:pt-2 ${
          veryDense ? "gap-[3px] md:gap-1" : dense ? "gap-1 md:gap-2" : "gap-2.5 md:gap-3"
        }`}
      >
        {series.map((b) => {
          const label = bucketLabel(period, b.cur_start);
          const isPeak = b === peak && hasData;
          const cur = (b.cur_plays ?? 0) / max;
          const prev = b.prev_plays / max;
          return (
            <div key={b.bucket} className="flex h-full min-w-0 flex-1 items-end justify-center gap-0.5 md:gap-[5px]">
              {/* Barra del periodo elegido, con su cifra encima */}
              <div className="flex w-[44%] max-w-[34px] flex-col items-center gap-[5px]">
                <span
                  aria-hidden="true"
                  className={`whitespace-nowrap max-md:hidden ${veryDense ? "text-[10px]" : dense ? "text-[11px]" : "text-[13px]"} ${
                    isPeak ? "font-bold" : "font-semibold"
                  }`}
                >
                  {b.cur_plays ?? ""}
                </span>
                <div
                  title={`${label.long}: ${b.cur_plays === null ? "aún no ha llegado" : `${fmtInt(b.cur_plays)} escuchas`}`}
                  className="h-[calc(var(--v)*78px)] w-full rounded-t-[4px] rounded-b-[2px] bg-acento md:h-[calc(var(--v)*190px)] md:rounded-t-[7px]"
                  style={{ "--v": cur } as React.CSSProperties}
                />
              </div>
              {/* Barra del periodo anterior */}
              <div className="flex w-[44%] max-w-[34px] flex-col items-center gap-[5px]">
                {!veryDense && (
                  <span aria-hidden="true" className={`whitespace-nowrap text-texto-2 max-md:hidden ${dense ? "text-[10px]" : "text-xs"}`}>
                    {b.prev_plays}
                  </span>
                )}
                <div
                  title={`${label.long} (${legend.prev.toLowerCase()}): ${fmtInt(b.prev_plays)} escuchas`}
                  className="h-[calc(var(--v)*78px)] w-full rounded-t-[4px] rounded-b-[2px] bg-barra-previa md:h-[calc(var(--v)*190px)] md:rounded-t-[7px]"
                  style={{ "--v": prev } as React.CSSProperties}
                />
              </div>
            </div>
          );
        })}
      </div>

      {/* Etiquetas del eje: en móvil, con muchas casillas, solo algunas */}
      <div aria-hidden="true" className={`flex md:px-1 ${veryDense ? "gap-[3px] md:gap-1" : dense ? "gap-1 md:gap-2" : "gap-2.5 md:gap-3"}`}>
        {series.map((b, i) => {
          const isPeak = b === peak && hasData;
          const sparse = dense && i % (period === "day" ? 3 : 5) !== 0;
          return (
            <span
              key={b.bucket}
              className={`min-w-0 flex-1 text-center ${veryDense ? "text-[10px] md:text-[11px]" : "text-[11px] md:text-[13px]"} ${
                isPeak ? "font-bold text-texto" : "font-semibold text-texto-2 md:font-medium"
              }`}
            >
              <span className={sparse ? "max-md:invisible" : ""}>{bucketLabel(period, b.cur_start).short}</span>
            </span>
          );
        })}
      </div>
    </section>
  );
}

export function DailyBarsSkeleton() {
  return (
    <Loading label="las escuchas por día">
      <div className={`${PANEL} md:min-h-[360px]`}>
        <Bone className="h-5 w-44" />
        <Bone className="h-3 w-64 max-md:hidden" />
        <div className="mt-auto flex h-20 items-end gap-3 md:h-[190px]">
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
