// Obsesión de la semana: la canción con más exceso de escuchas en los 7 días
// que terminan en el periodo elegido, frente a su media semanal de los 90
// días anteriores.
//
// Fondo "ambiental": la propia portada, muy desenfocada (blur 60 px), con una
// capa encima (--heroe-capa) que garantiza el contraste del texto.
import { Loading } from "@/components/skeleton";
import { TruncText } from "@/components/trunc-text";
import { getObsession } from "@/lib/data";
import { fmtDec1, fmtInt } from "@/lib/format";
import { WEEKDAY_INITIALS, dayLong } from "@/lib/period";

const WEEKDAY_NAMES = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"];
const PANEL = "relative overflow-hidden rounded-[18px] bg-superficie md:rounded-panel";

function weekdayOf(iso: string) {
  const d = new Date(`${iso}T12:00:00Z`);
  return (d.getUTCDay() + 6) % 7;
}

export async function ObsessionPanel({ anchor }: { anchor: string }) {
  const o = await getObsession(anchor);

  if (!o) {
    return (
      <article aria-labelledby="obs-h" className={`${PANEL} flex flex-col gap-3 p-5 md:p-8`}>
        <span className="text-[11px] font-semibold uppercase tracking-[0.04em] text-texto-2 md:text-[13px]">Obsesión de la semana</span>
        <h2 id="obs-h" className="text-2xl font-extrabold leading-tight tracking-[-0.03em] md:text-[28px]">
          Ninguna canción en bucle
        </h2>
        <p className="text-sm text-texto-2 md:text-[15px]">
          Ninguna canción ha sumado 5 escuchas o más en estos 7 días, ni el doble de su media habitual.
        </p>
      </article>
    );
  }

  const max = Math.max(1, ...o.daily.map((d) => d.escuchas));
  const hasStreak = o.max_streak >= 2;
  const streakText = hasStreak ? (
    <>
      El {WEEKDAY_NAMES[weekdayOf(o.max_streak_date)]} la pusiste{" "}
      <span className="font-bold text-heroe-texto">{o.max_streak} veces seguidas</span>.
    </>
  ) : (
    <>La has escuchado {o.daily.filter((d) => d.escuchas > 0).length} de los últimos 7 días.</>
  );
  // Día resaltado en la minigráfica: el de las escuchas seguidas o, si no, el de más escuchas
  const highlight = hasStreak ? o.max_streak_date : o.daily.reduce((a, b) => (b.escuchas > a.escuchas ? b : a)).fecha;
  const cover = o.cover_url ?? o.cover_md;
  // «Artista · Álbum» (el álbum en el que más ha sonado; se omite si coincide con la canción)
  const byline = o.album_name && o.album_name !== o.name ? `${o.artist_name} · ${o.album_name}` : o.artist_name;
  const blurSrc = o.cover_md ?? o.cover_url; // para desenfocar basta la mediana

  return (
    <article aria-labelledby="obs-h" className={PANEL}>
      {blurSrc && (
        <img
          src={blurSrc}
          alt=""
          aria-hidden="true"
          className="absolute -left-[20%] -top-[40%] h-[180%] w-[140%] max-w-none object-cover opacity-85 blur-[40px] saturate-[1.2] md:-left-[10%] md:-top-[30%] md:h-[160%] md:w-[120%] md:blur-[60px]"
        />
      )}
      <div aria-hidden="true" className="absolute inset-0 bg-heroe-capa" />

      <div className="relative flex flex-wrap items-center gap-3.5 p-3.5 text-heroe-texto md:gap-8 md:p-8">
        {cover && (
          <img
            src={cover}
            alt={`Portada de ${o.name}`}
            width={220}
            height={220}
            className="size-[92px] flex-none rounded-[10px] object-cover shadow-[0_10px_24px_rgba(0,0,0,0.35)] md:size-[220px] md:rounded-xl md:shadow-[0_20px_50px_rgba(0,0,0,0.35)]"
          />
        )}

        <div className="flex min-w-0 flex-[1_1_180px] flex-col gap-1 md:flex-[1_1_280px] md:gap-3.5">
          <span className="text-[11px] font-semibold uppercase tracking-[0.04em] text-heroe-texto-2 md:text-[13px]">
            Obsesión de la semana
          </span>
          <div>
            <TruncText
              as="h2"
              id="obs-h"
              text={o.name}
              lines={2}
              className="text-xl font-extrabold leading-[1.1] tracking-[-0.03em] md:text-[44px] md:leading-[1.02] md:tracking-[-0.035em]"
            />
            <TruncText
              as="p"
              text={byline}
              className="mt-0.5 text-[13px] text-heroe-texto-2 md:mt-1.5 md:text-[19px] md:font-medium"
            />
          </div>
          {/* Móvil: las cifras en una línea */}
          <p className="text-[13px] md:hidden">
            <span className="font-bold">{fmtInt(o.plays_7d)}</span> escuchas · <span className="font-bold">{fmtDec1(o.ratio)}×</span> tu media
          </p>
          <p className="text-xs text-heroe-texto-2 md:text-sm">{streakText}</p>
        </div>

        {/* Escritorio: cifras grandes y minigráfica de los 7 días */}
        <div className="hidden min-w-[240px] flex-[0_1_300px] flex-col gap-4 md:flex">
          <div className="flex gap-7">
            <div>
              <div className="text-[40px] font-extrabold leading-none tracking-[-0.035em]">{fmtInt(o.plays_7d)}</div>
              <div className="mt-1 text-[13px] text-heroe-texto-2">escuchas</div>
            </div>
            <div>
              <div className="text-[40px] font-extrabold leading-none tracking-[-0.035em]">{fmtDec1(o.ratio)}×</div>
              <div className="mt-1 text-[13px] text-heroe-texto-2">tu media semanal</div>
            </div>
          </div>
          <div
            role="img"
            aria-label={`Escuchas diarias de la canción en los últimos 7 días: ${o.daily
              .map((d) => `${dayLong(d.fecha)}, ${d.escuchas}`)
              .join("; ")}`}
            className="flex h-16 items-end gap-1.5"
          >
            {o.daily.map((d) => (
              <div key={d.fecha} className="flex flex-1 flex-col items-center gap-[5px]">
                <div
                  className={`w-full rounded ${d.fecha === highlight ? "bg-spark-on" : "bg-spark-off"}`}
                  style={{ height: Math.round((d.escuchas / max) * 44) + 4 }}
                />
                <span aria-hidden="true" className="text-[11px] text-heroe-texto-2">{WEEKDAY_INITIALS[weekdayOf(d.fecha)]}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </article>
  );
}

export function ObsessionSkeleton() {
  return (
    <Loading label="la obsesión de la semana">
      <div className={`${PANEL} flex items-center gap-3.5 p-3.5 md:min-h-[284px] md:gap-8 md:p-8`}>
        <div className="size-[92px] flex-none rounded-xl bg-elevado md:size-[220px]" />
        <div className="flex flex-1 flex-col gap-3">
          <div className="h-3 w-40 rounded bg-elevado" />
          <div className="h-8 w-56 rounded bg-elevado" />
          <div className="h-4 w-32 rounded bg-elevado" />
        </div>
      </div>
    </Loading>
  );
}
