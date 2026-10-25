// Reloj de escucha (radial) y mapa de calor hora × día de la semana.
// Los dos salen de la misma consulta (api_clock con todos los días): el
// reloj se calcula aquí solo con los días del filtro, y el mapa de calor
// enseña la semana entera atenuando los días que no entran en el filtro.
//
// Sin librería de gráficos: el reloj es un SVG dibujado en el servidor (24
// barras rotadas 15° cada una) y el mapa de calor, una rejilla HTML/CSS.
//
// Cambio de hora: las horas son horas locales (Madrid). El domingo de otoño
// la franja 02:00–03:00 ocurre dos veces y sus escuchas suman en la barra /
// celda de las 2 h (cada escucha una sola vez); el de primavera no hay 2 h.
import { Bone, Loading } from "@/components/skeleton";
import {
  DAY_SHORT, WINDOW_DAYS, heatInsight, heatLevel, heatThresholds, hourlySeries, inFilter, pad2, peakIndex,
  type DayFilter,
} from "@/lib/clock";
import { getClock } from "@/lib/data";
import { fmtDec1 } from "@/lib/format";
import { addDays } from "@/lib/period";
import type { ClockCell } from "@/lib/types";

const PANEL = "flex min-w-0 flex-col gap-4 rounded-[18px] bg-superficie p-4 md:rounded-panel md:p-7";
const LEVELS = ["bg-calor-0", "bg-calor-1", "bg-calor-2", "bg-calor-3", "bg-calor-4"];
const DAY_LONG_PLURAL = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábados", "domingos"];

// ---------------------------------------------------------------------
// Reloj radial
// ---------------------------------------------------------------------

// Geometría (unidades del viewBox de 420 × 420): las barras nacen a 64 del
// centro y miden como mucho 116, hasta el círculo discontinuo de radio 180.
const C = 210;
const R0 = 64;
const MAX = 116;

function RadialClock({ series }: { series: number[] }) {
  const max = Math.max(...series, 0.0001);
  const peak = peakIndex(series);
  const hasData = series.some((v) => v > 0);
  const top3 = series
    .map((v, h) => ({ v, h }))
    .sort((a, b) => b.v - a.v)
    .slice(0, 3)
    .map((x) => `de ${pad2(x.h)}:00 a ${pad2((x.h + 1) % 24)}:00 (${fmtDec1(x.v)} escuchas de media)`);

  return (
    <svg
      viewBox="0 0 420 420"
      role="img"
      aria-label={
        hasData
          ? `Reloj de 24 horas: cada barra es una hora y su longitud, las escuchas de media por día. ` +
            `Las horas con más escuchas: ${top3.join("; ")}.`
          : "Reloj de 24 horas: sin escuchas en estos días."
      }
      className="mx-auto block w-full max-w-[420px]"
    >
      <circle cx={C} cy={C} r={R0 + MAX} fill="none" stroke="var(--divisor)" strokeDasharray="4 6" />
      {series.map((v, h) => {
        const len = Math.max(4, Math.round((v / max) * MAX));
        return (
          <rect
            key={h}
            x={C - 5}
            y={C - R0 - len}
            width={10}
            height={len}
            rx={5}
            transform={`rotate(${h * 15} ${C} ${C})`}
            fill="var(--acento)"
            // La hora punta, en acento pleno; el resto, más suave
            opacity={h === peak && hasData ? 1 : 0.42}
          >
            <title>{`${pad2(h)}:00 – ${pad2((h + 1) % 24)}:00 · ${fmtDec1(v)} escuchas de media`}</title>
          </rect>
        );
      })}
      {/* Marcas de 00, 06, 12 y 18 h */}
      <g aria-hidden="true" fontSize="12" fill="var(--texto-2)" textAnchor="middle">
        <text x={C} y={14}>00</text>
        <text x={412} y={C + 4} textAnchor="end">06</text>
        <text x={C} y={414}>12</text>
        <text x={8} y={C + 4} textAnchor="start">18</text>
      </g>
      {/* Centro: la hora punta */}
      <circle cx={C} cy={C} r={58} fill="var(--elevado)" />
      <text x={C} y={C + 6} textAnchor="middle" fontSize="32" fontWeight="700" fill="var(--acento-texto)" letterSpacing="-1">
        {hasData ? `${pad2(peak)} h` : "—"}
      </text>
      <text x={C} y={C + 28} textAnchor="middle" fontSize="12" fill="var(--texto-2)">hora punta</text>
    </svg>
  );
}

// ---------------------------------------------------------------------
// Mapa de calor
// ---------------------------------------------------------------------

function Heatmap({ cells, filter }: { cells: ClockCell[]; filter: DayFilter }) {
  const t = heatThresholds(cells);
  const byDay = [1, 2, 3, 4, 5, 6, 7].map((dow) => cells.filter((c) => c.dow === dow).sort((a, b) => a.hour - b.hour));
  return (
    // En móvil cabe entero (celdas más pequeñas, horas cada 6); desde md, celdas grandes
    <div
      role="img"
      aria-label={`Mapa de calor de escuchas por hora y día de la semana, como media por día. ${heatInsight(cells, filter)}`}
      className="flex flex-col gap-[3px] md:gap-1"
    >
        <div aria-hidden="true" className="flex gap-[2px] pl-[30px] text-[10px] text-texto-2 md:gap-1 md:pl-[38px] md:text-[11px]">
          {Array.from({ length: 24 }, (_, h) => (
            <span key={h} className="min-w-0 flex-1 overflow-visible whitespace-nowrap">
              <span className="md:hidden">{h % 6 === 0 ? pad2(h) : ""}</span>
              <span className="max-md:hidden">{h % 3 === 0 ? pad2(h) : ""}</span>
            </span>
          ))}
        </div>
        {byDay.map((row, d) => {
          const dim = !inFilter(d + 1, filter);
          return (
            <div key={d} className={`flex items-center gap-[2px] md:gap-1 ${dim ? "opacity-30" : ""}`}>
              <span aria-hidden="true" className="w-7 flex-none text-[11px] font-bold text-texto-2 md:w-[34px] md:text-xs">{DAY_SHORT[d]}</span>
              {row.map((c) => (
                <span
                  key={c.hour}
                  title={`${DAY_LONG_PLURAL[d]} ${pad2(c.hour)}:00 · ${fmtDec1(c.avg_plays)} escuchas de media`}
                  className={`h-[22px] min-w-0 flex-1 rounded-[3px] md:h-[34px] md:rounded-[5px] ${LEVELS[heatLevel(c.avg_plays, t)]}`}
                />
              ))}
            </div>
          );
        })}
    </div>
  );
}

// ---------------------------------------------------------------------
// Datos en tabla, solo para lectores de pantalla
// ---------------------------------------------------------------------
// Los gráficos son role="img" (un lector de pantalla lee solo su aria-label)
// y el texto emergente (title) no sirve con el teclado ni en el móvil. Por
// eso cada gráfico va acompañado de una tabla invisible con TODOS sus
// valores, que el lector de pantalla puede recorrer celda a celda.

function ClockTable({ series, caption }: { series: number[]; caption: string }) {
  return (
    <table className="sr-only">
      <caption>{caption}</caption>
      <thead>
        <tr><th scope="col">Hora</th><th scope="col">Escuchas de media por día</th></tr>
      </thead>
      <tbody>
        {series.map((v, h) => (
          <tr key={h}>
            <th scope="row">{`${pad2(h)}:00 – ${pad2((h + 1) % 24)}:00`}</th>
            <td>{fmtDec1(v)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function HeatTable({ cells, filter }: { cells: ClockCell[]; filter: DayFilter }) {
  return (
    <table className="sr-only">
      <caption>Escuchas de media por hora y día de la semana (filas: días; columnas: horas)</caption>
      <thead>
        <tr>
          <th scope="col">Día</th>
          {Array.from({ length: 24 }, (_, h) => <th key={h} scope="col">{`${pad2(h)} h`}</th>)}
        </tr>
      </thead>
      <tbody>
        {[1, 2, 3, 4, 5, 6, 7].map((dow) => (
          <tr key={dow}>
            <th scope="row">
              {DAY_LONG_PLURAL[dow - 1]}
              {!inFilter(dow, filter) && " (fuera del filtro)"}
            </th>
            {cells.filter((c) => c.dow === dow).sort((a, b) => a.hour - b.hour).map((c) => (
              <td key={c.hour}>{fmtDec1(c.avg_plays)}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function HeatLegend() {
  return (
    <div aria-hidden="true" className="flex items-center gap-1 text-xs text-texto-2">
      <span className="mr-1">Menos</span>
      {LEVELS.map((c) => <span key={c} className={`size-3 rounded-[3px] ${c}`} />)}
      <span className="ml-1">Más</span>
    </div>
  );
}

// ---------------------------------------------------------------------

export async function ClockPanels({ today, filter }: { today: string; filter: DayFilter }) {
  const cells = await getClock(addDays(today, -(WINDOW_DAYS - 1)), today, "todos");
  const series = hourlySeries(cells, filter);

  return (
    <div className="flex flex-wrap gap-3 md:gap-5">
      <section aria-labelledby="clock-h" className={`${PANEL} flex-[1_1_420px]`}>
        <div>
          <h2 id="clock-h" className="text-[17px] font-bold tracking-[-0.02em] md:text-[22px]">Reloj de escucha</h2>
          <p className="mt-1 text-[13px] text-texto-2 md:text-sm">Cada barra es una hora; cuanto más larga, más escuchas.</p>
        </div>
        <RadialClock series={series} />
        <ClockTable series={series} caption="Escuchas de media por día en cada hora (reloj de escucha)" />
      </section>

      <section aria-labelledby="heat-h" className={`${PANEL} flex-[1.4_1_560px] gap-[18px]`}>
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 id="heat-h" className="text-[17px] font-bold tracking-[-0.02em] md:text-[22px]">Hora × día de la semana</h2>
            <p className="mt-1 text-[13px] text-texto-2 md:text-sm">{heatInsight(cells, filter)}</p>
          </div>
          <HeatLegend />
        </div>
        <div className="mt-auto">
          <Heatmap cells={cells} filter={filter} />
          <HeatTable cells={cells} filter={filter} />
        </div>
      </section>
    </div>
  );
}

export function ClockPanelsSkeleton() {
  return (
    <Loading label="el reloj de escucha">
      <div className="flex flex-wrap gap-3 md:gap-5">
        <div className={`${PANEL} flex-[1_1_420px]`}>
          <Bone className="h-5 w-44" />
          <Bone className="mx-auto aspect-square w-full max-w-[420px] rounded-full" />
        </div>
        <div className={`${PANEL} flex-[1.4_1_560px]`}>
          <Bone className="h-5 w-56" />
          <Bone className="mt-auto h-[260px] w-full" />
        </div>
      </div>
    </Loading>
  );
}
