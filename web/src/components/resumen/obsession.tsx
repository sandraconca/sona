// Obsesión de la semana (panel oscuro): la canción con más exceso de
// escuchas en los 7 días que terminan en el periodo elegido, frente a su
// media semanal de los 90 días anteriores.
import { Loading } from "@/components/skeleton";
import { getObsession } from "@/lib/data";
import { fmtDec1, fmtInt } from "@/lib/format";
import { WEEKDAY_INITIALS, dayLong } from "@/lib/period";

const WEEKDAY_NAMES = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"];

function weekdayOf(iso: string) {
  const d = new Date(`${iso}T12:00:00Z`);
  return (d.getUTCDay() + 6) % 7;
}

export async function ObsessionPanel({ anchor }: { anchor: string }) {
  const o = await getObsession(anchor);

  if (!o) {
    return (
      <article aria-labelledby="obs-h" className="flex min-w-0 flex-[1_1_500px] flex-col justify-center gap-3 rounded-panel bg-panel p-7 text-white">
        <span className="text-xs font-bold uppercase tracking-[0.12em] text-melocoton">Obsesión de la semana</span>
        <h2 id="obs-h" className="font-display text-[28px] font-semibold leading-tight tracking-[-0.03em]">
          Ninguna canción en bucle
        </h2>
        <p className="text-[15px] text-sobre-oscuro">
          Ninguna canción ha sumado 5 escuchas o más en estos 7 días, ni el doble de su media habitual.
        </p>
      </article>
    );
  }

  const max = Math.max(1, ...o.daily.map((d) => d.escuchas));
  const streakText =
    o.max_streak >= 2
      ? `El ${WEEKDAY_NAMES[weekdayOf(o.max_streak_date)]} la pusiste ${o.max_streak} veces seguidas.`
      : `La has escuchado ${o.daily.filter((d) => d.escuchas > 0).length} de los últimos 7 días.`;
  const cover = o.cover_url ?? o.cover_md;

  return (
    <article
      aria-labelledby="obs-h"
      className="flex min-w-0 flex-[1_1_500px] flex-wrap items-center gap-7 rounded-panel bg-panel p-7 text-white"
    >
      {cover ? (
        <img
          src={cover}
          alt={`Portada de ${o.name}`}
          width={220}
          height={220}
          className="size-[220px] flex-none rounded-2xl object-cover shadow-[0_18px_40px_rgba(0,0,0,0.35)] max-sm:size-[160px]"
        />
      ) : null}
      <div className="flex min-w-0 flex-[1_1_220px] flex-col gap-4">
        <span className="text-xs font-bold uppercase tracking-[0.12em] text-melocoton">Obsesión de la semana</span>
        <div>
          <h2 id="obs-h" className="font-display text-[36px] font-semibold leading-[1.02] tracking-[-0.035em]">{o.name}</h2>
          <p className="mt-2 text-[15px] text-sobre-oscuro">{o.artist_name}</p>
        </div>
        <div className="flex gap-7">
          <div>
            <div className="font-display text-[40px] font-medium leading-none tracking-[-0.04em]">{fmtInt(o.plays_7d)}</div>
            <div className="mt-1 text-[13px] text-sobre-oscuro">escuchas</div>
          </div>
          <div>
            <div className="font-display text-[40px] font-medium leading-none tracking-[-0.04em]">{fmtDec1(o.ratio)}×</div>
            <div className="mt-1 text-[13px] text-sobre-oscuro">tu media semanal</div>
          </div>
        </div>
        <div
          role="img"
          aria-label={`Escuchas diarias de la canción en los últimos 7 días: ${o.daily
            .map((d) => `${dayLong(d.fecha)}, ${d.escuchas}`)
            .join("; ")}`}
          className="flex h-11 items-end gap-1.5"
        >
          {o.daily.map((d) => (
            <div key={d.fecha} className="flex flex-1 flex-col items-center gap-1">
              <div
                className="w-full rounded bg-melocoton"
                style={{ height: Math.round((d.escuchas / max) * 40) + 4, opacity: d.escuchas ? 1 : 0.25 }}
              />
            </div>
          ))}
        </div>
        <div aria-hidden="true" className="-mt-3 flex gap-1.5 text-[11px] text-sobre-oscuro">
          {o.daily.map((d) => (
            <span key={d.fecha} className="flex-1 text-center">{WEEKDAY_INITIALS[weekdayOf(d.fecha)]}</span>
          ))}
        </div>
        <p className="text-[13px] text-sobre-oscuro">{streakText}</p>
      </div>
    </article>
  );
}

export function ObsessionSkeleton() {
  return (
    <Loading label="la obsesión de la semana">
      <div className="flex min-h-[276px] min-w-0 flex-[1_1_500px] items-center gap-7 rounded-panel bg-panel p-7">
        <div className="size-[220px] flex-none rounded-2xl bg-white/10 max-sm:size-[160px]" />
        <div className="flex flex-1 flex-col gap-4">
          <div className="h-3 w-40 rounded bg-white/10" />
          <div className="h-8 w-56 rounded bg-white/10" />
          <div className="h-10 w-48 rounded bg-white/10" />
        </div>
      </div>
    </Loading>
  );
}

