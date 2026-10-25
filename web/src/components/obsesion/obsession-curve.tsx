// "Cómo va esta obsesión": escuchas por día de los últimos 30 días (SVG
// dibujado en el servidor) y, en discontinua, tu obsesión típica alineada
// en la primera escucha. Marcas: flechazo, pico y hoy.
// Accesible: aria-label con el resumen, un <title> por barra y una tabla
// oculta con todos los valores.
import { Bone, Loading } from "@/components/skeleton";
import { getObsessionDetail } from "@/lib/data";
import { fmtInt } from "@/lib/format";
import { shortDay, typicalMetrics, versusTypical } from "@/lib/obsession";
import { monthYearLong } from "@/lib/period";
import type { ObsessionEntity } from "@/lib/types";

const PANEL = "flex min-w-0 flex-col gap-3.5 rounded-[18px] bg-superficie p-4 md:rounded-panel md:p-6";
const W = 1000;
const H = 220;

const LEGEND: Record<ObsessionEntity, string> = {
  track: "Escuchas por día",
  artist: "Escuchas del artista por día",
  album: "Escuchas del álbum por día",
};

export async function ObsessionCurve({ kind, today }: { kind: ObsessionEntity; today: string }) {
  const o = await getObsessionDetail(kind, today);
  if (!o) return null;

  // Ventana: 30 días, salvo que el flechazo sea reciente; entonces empieza
  // una semana antes de la primera escucha (mínimo 14 días a la vista).
  const fi = o.daily.findIndex((d) => d.fecha === o.first_day);
  const start = fi > 7 ? Math.min(fi - 7, o.daily.length - 14) : 0;
  const daily = o.daily.slice(start);
  const vals = daily.map((d) => d.escuchas);
  const n = vals.length;
  const slot = W / n;
  const bw = slot * 0.62;
  const max = Math.max(4, ...vals);
  const top = Math.ceil(max / 4) * 4;                       // escala redonda
  const firstIndex = daily.findIndex((d) => d.fecha === o.first_day);
  const peakIndex = vals.indexOf(Math.max(...vals));
  const xMid = (i: number) => i * slot + slot / 2;
  const yOf = (v: number) => H - (v / top) * (H - 6);

  // Obsesión típica: escalada al nivel de esta (escuchas por día en su pico)
  const t = o.typical;
  const metrics = t ? typicalMetrics(t.curve) : null;
  let typicalPath: string | null = null;
  if (t && firstIndex >= 0) {
    const pts = [];
    // Se compara la FORMA: la típica se escala al máximo diario de esta obsesión
    const scale = Math.max(...vals.slice(firstIndex));
    for (let i = firstIndex; i < n && i - firstIndex < t.curve.length; i++) {
      pts.push(`${xMid(i).toFixed(1)} ${yOf(t.curve[i - firstIndex] * scale).toFixed(1)}`);
    }
    typicalPath = `M${pts.join(" L")}`;
  }
  const versus = t ? versusTypical(vals, firstIndex, t.curve) : null;

  let intro: string;
  if (t && metrics) {
    const half = metrics.halfAfterPeak;
    intro =
      `Tus obsesiones llegan a su pico ${metrics.peakDay + 1} días después de la primera escucha` +
      (half !== null ? ` y caen a la mitad ${half} ${half === 1 ? "día" : "días"} después.` : ".") +
      ` Esta va por el día ${o.day_n}` +
      (versus === "above" ? " y sigue por encima de lo habitual: pinta a obsesión larga."
        : versus === "below" ? " y ya va bajando, como suele pasar."
        : versus === "similar" ? ", al ritmo de siempre." : ".");
  } else {
    intro = `Ya la conocías de antes (primera escucha: ${monthYearLong(o.first_day)}), así que no se compara con tu obsesión típica, que empieza en el flechazo.`;
  }

  // Marcas sobre el gráfico (posición en % del ancho)
  const marks: { i: number; title: string; sub: string; pos: "start" | "mid" | "end" }[] = [];
  if (firstIndex >= 0) marks.push({ i: firstIndex, title: "Flechazo", sub: `${shortDay(o.first_day)} · primera escucha`, pos: "start" });
  if (vals[peakIndex] > 0 && peakIndex !== n - 1 && Math.abs(peakIndex - firstIndex) > 4) {
    marks.push({ i: peakIndex, title: "Pico", sub: `${shortDay(daily[peakIndex].fecha)} · ${vals[peakIndex]} escuchas`, pos: "mid" });
  }
  // "Hoy" solo si no queda encima de otra marca
  if (marks.every((m) => n - 1 - m.i > 5)) marks.push({ i: n - 1, title: "Hoy", sub: `día ${o.day_n}`, pos: "end" });
  const pct = (i: number) => (xMid(i) / W) * 100;

  const aria =
    `${LEGEND[kind]} del ${shortDay(daily[0].fecha)} al ${shortDay(daily[n - 1].fecha)}. ` +
    `Máximo: ${vals[peakIndex]} escuchas el ${shortDay(daily[peakIndex].fecha)}.` +
    (typicalPath ? " La línea discontinua es tu obsesión típica, alineada con su primera escucha." : "");

  return (
    <section aria-labelledby="curva-h" className={`${PANEL} flex-[1.7_1_600px]`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="curva-h" className="text-[17px] font-bold tracking-[-0.02em] md:text-[22px]">Cómo va esta obsesión</h2>
          <p className="mt-1 max-w-[560px] text-[13px] leading-[1.45] text-texto-2 md:text-sm">{intro}</p>
        </div>
        <div className="flex flex-col gap-1.5 text-xs text-texto-2 md:text-[13px]">
          <span className="flex items-center gap-2">
            <span aria-hidden="true" className="size-3 rounded-[3px] bg-acento" />
            {LEGEND[kind]}
          </span>
          {typicalPath && (
            <span className="flex items-center gap-2">
              <svg width="18" height="12" aria-hidden="true">
                <line x1="0" y1="6" x2="18" y2="6" stroke="var(--heroe-texto-2)" strokeWidth="2" strokeDasharray="4 3" />
              </svg>
              Tu obsesión típica
            </span>
          )}
        </div>
      </div>

      <div className="relative pt-10">
        {marks.map((m) => (
          <div
            key={m.title}
            aria-hidden="true"
            className={`absolute top-0 flex flex-col gap-px whitespace-nowrap max-md:hidden ${
              m.pos === "end" ? "-translate-x-full items-end" : m.pos === "start" ? "-translate-x-2 items-start" : "-translate-x-1/2 items-center"
            }`}
            style={{ left: `${pct(m.i)}%` }}
          >
            <span className="text-xs font-bold">{m.title}</span>
            <span className="text-xs text-texto-2">{m.sub}</span>
          </div>
        ))}
        <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label={aria} className="block h-[160px] w-full md:h-[220px]">
          {[0.25, 0.5, 0.75].map((p) => (
            <line key={p} x1="0" x2={W} y1={H * p} y2={H * p} stroke="var(--divisor)" strokeWidth="1" vectorEffect="non-scaling-stroke" />
          ))}
          {vals.map((v, i) => {
            const h = v > 0 ? Math.max(3, (v / top) * (H - 6)) : 0;
            return (
              <rect
                key={i}
                x={(i * slot + (slot - bw) / 2).toFixed(1)}
                width={bw.toFixed(1)}
                y={(H - h).toFixed(1)}
                height={h.toFixed(1)}
                rx="3"
                fill="var(--acento)"
                // Antes del flechazo, más apagado
                opacity={firstIndex >= 0 && i < firstIndex ? 0.3 : 1}
              >
                <title>{`${shortDay(daily[i].fecha)}: ${fmtInt(v)} escuchas`}</title>
              </rect>
            );
          })}
          {typicalPath && (
            <path d={typicalPath} fill="none" stroke="var(--heroe-texto-2)" strokeWidth="2" strokeDasharray="6 5" vectorEffect="non-scaling-stroke" />
          )}
          {marks.map((m) => (
            <line
              key={m.title}
              x1={xMid(m.i)} x2={xMid(m.i)} y1="0" y2={H}
              stroke="var(--texto)" strokeOpacity="0.45" strokeDasharray="3 4" vectorEffect="non-scaling-stroke"
            />
          ))}
        </svg>
        <div aria-hidden="true" className="relative mt-1.5 h-[22px] border-t border-eje">
          {[0, Math.round(n / 4), Math.round(n / 2), Math.round((3 * n) / 4), n - 1].map((i, j, all) => (
            <span
              key={i}
              // En móvil, solo inicio, mitad y final (si no, las fechas se pisan)
              className={`absolute top-1.5 whitespace-nowrap text-xs text-texto-2 ${j === 0 ? "" : j === all.length - 1 ? "-translate-x-full" : "-translate-x-1/2"} ${j === 1 || j === 3 ? "max-md:hidden" : ""}`}
              style={{ left: j === 0 ? 0 : j === all.length - 1 ? "100%" : `${pct(i)}%` }}
            >
              {shortDay(daily[i].fecha)}
            </span>
          ))}
        </div>
      </div>

      <table className="sr-only">
        <caption>{LEGEND[kind]} día a día</caption>
        <thead><tr><th scope="col">Día</th><th scope="col">Escuchas</th></tr></thead>
        <tbody>
          {daily.map((d) => (
            <tr key={d.fecha}><th scope="row">{shortDay(d.fecha)}</th><td>{d.escuchas}</td></tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

export function ObsessionCurveSkeleton() {
  return (
    <Loading label="la curva de la obsesión">
      <div className={`${PANEL} flex-[1.7_1_600px]`}>
        <Bone className="h-5 w-56" />
        <Bone className="h-3 w-80" />
        <Bone className="mt-6 h-[160px] w-full md:h-[220px]" />
      </div>
    </Loading>
  );
}
