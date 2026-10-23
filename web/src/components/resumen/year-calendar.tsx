// "Tu año en escuchas": un cuadrado por día de los últimos 12 meses, en
// columnas de semana (lunes arriba). HTML/CSS como en el diseño, sin librería.
// Color según el nivel de escucha del día (cuartiles de los días con escuchas).
import { Bone, Loading } from "@/components/skeleton";
import { getCalendar, getStreaks } from "@/lib/data";
import { fmtInt } from "@/lib/format";
import { addDays, dayLong, monthShort, periodStart } from "@/lib/period";
import type { CalendarDay } from "@/lib/types";

const LEVELS = ["bg-calor-0", "bg-calor-1", "bg-calor-2", "bg-calor-3", "bg-calor-4"];

/** Umbrales de nivel: cuartiles de los días con alguna escucha. */
export function levelThresholds(days: CalendarDay[]): number[] {
  const v = days.map((d) => d.plays).filter((p) => p > 0).sort((a, b) => a - b);
  if (!v.length) return [1, 1, 1];
  const q = (f: number) => v[Math.min(v.length - 1, Math.floor(f * v.length))];
  return [q(0.25), q(0.5), q(0.75)];
}

function level(plays: number, t: number[]): number {
  if (plays <= 0) return 0;
  if (plays <= t[0]) return 1;
  if (plays <= t[1]) return 2;
  if (plays <= t[2]) return 3;
  return 4;
}

export async function YearCalendar({ today }: { today: string }) {
  // Desde el lunes de hace 52 semanas: 53 columnas completas hasta hoy
  const from = periodStart("week", addDays(today, -364));
  const [days, streaks] = await Promise.all([getCalendar(from, today), getStreaks()]);
  const t = levelThresholds(days);

  const weeks: CalendarDay[][] = [];
  days.forEach((d, i) => {
    if (i % 7 === 0) weeks.push([]);
    weeks[weeks.length - 1].push(d);
  });

  // Etiqueta de mes encima de la primera semana en que empieza cada mes
  // (la primera columna solo lleva su mes si el siguiente tarda en empezar,
  // para que no se solapen "oct" y "nov")
  const monthAt = weeks.map((w, i) => {
    const first = w.find((d) => d.date.endsWith("-01")) ?? (i === 0 ? w[0] : undefined);
    if (i === 0 && weeks.slice(1, 3).some((x) => x.some((d) => d.date.endsWith("-01")))) return "";
    return first ? monthShort(first.date) : "";
  });

  const active = days.filter((d) => d.plays > 0).length;
  const best = days.reduce((a, b) => (b.plays > a.plays ? b : a), days[0]);
  const ariaLabel = `Calendario de actividad de los últimos 12 meses, un cuadrado por día. ` +
    `Días con escuchas: ${active}. Día con más escuchas: ${best ? `${dayLong(best.date)}, ${best.plays}` : "ninguno"}.`;

  const streakNow = streaks.current_len;
  return (
    <section aria-labelledby="cal-h" className="flex flex-col gap-[18px] rounded-[18px] bg-superficie p-4 md:rounded-panel md:p-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="cal-h" className="text-[17px] font-bold tracking-[-0.02em] md:text-[22px]">Tu año en escuchas</h2>
          <p className="mt-1 text-[13px] text-texto-2 md:text-sm">
            Racha actual:{" "}
            <span className="font-bold text-texto">
              {streakNow === 0 ? "sin racha" : `${fmtInt(streakNow)} ${streakNow === 1 ? "día" : "días seguidos"}`}
            </span>
            {streakNow > 0 && !streaks.played_today && " (sigue viva si escuchas algo hoy)"} · Mejor racha:{" "}
            {fmtInt(streaks.best_len)} días
          </p>
        </div>
        <div aria-hidden="true" className="flex items-center gap-1 text-xs text-texto-2">
          <span className="mr-1">Menos</span>
          {LEVELS.map((c) => <span key={c} className={`size-[11px] rounded-[3px] ${c}`} />)}
          <span className="ml-1">Más</span>
        </div>
      </div>
      {/* En pantallas estrechas el calendario se desplaza en horizontal; con
          dirección "rtl" en el contenedor arranca mostrando lo más reciente
          (a la derecha). Dentro se vuelve a "ltr". */}
      <div className="overflow-x-auto [direction:rtl]">
        <div className="flex min-w-[790px] flex-col gap-2 [direction:ltr]">
          <div aria-hidden="true" className="flex gap-2 pl-[30px] text-xs text-texto-2">
            <div className="flex flex-1 justify-between gap-[3px]">
              {monthAt.map((m, i) => (
                <span key={i} className="w-[11px] overflow-visible whitespace-nowrap">{m}</span>
              ))}
            </div>
          </div>
          <div className="flex gap-2">
            <div aria-hidden="true" className="flex w-[22px] flex-none flex-col gap-[3px] text-[10px] leading-[11px] text-texto-2">
              {["L", "", "X", "", "V", "", ""].map((l, i) => <span key={i} className="h-[11px]">{l}</span>)}
            </div>
            <div role="img" aria-label={ariaLabel} className="flex flex-1 justify-between gap-[3px]">
              {weeks.map((w, i) => (
                <div key={i} className="flex flex-col gap-[3px]">
                  {w.map((d) => (
                    <span
                      key={d.date}
                      title={`${dayLong(d.date)}: ${fmtInt(d.plays)} escuchas`}
                      className={`size-[11px] rounded-[3px] ${d.date > today ? "bg-transparent" : LEVELS[level(d.plays, t)]}`}
                    />
                  ))}
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

export function YearCalendarSkeleton() {
  return (
    <Loading label="el calendario anual">
      <div className="flex flex-col gap-[18px] rounded-panel bg-superficie p-6">
        <Bone className="h-5 w-48" />
        <Bone className="h-3 w-72" />
        <Bone className="h-[110px] w-full" />
      </div>
    </Loading>
  );
}
