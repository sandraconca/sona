// "¿De qué año es tu música?": histograma del año de lanzamiento de lo que
// escuchaste en un año (el actual o el elegido en "Vuelve a un año"), con la
// mediana, la nostalgia (música de hace más de 10 años) y lo salido ese año.
// HTML/CSS en el servidor; la barra del propio año, en el color de acento.
import Link from "next/link";

import { Bone, Loading } from "@/components/skeleton";
import { getReleaseYears } from "@/lib/data";
import { fmtInt } from "@/lib/format";
import { AGE_FROM, ageBars, ageLine } from "@/lib/viaje";

const GROUP = "flex rounded-full bg-elevado p-[3px]";
const pill = (on: boolean) =>
  `flex min-h-[38px] flex-1 items-center justify-center rounded-full px-4 text-[13px] no-underline md:flex-none ${
    on ? "bg-segmento-activo font-semibold text-texto shadow-[var(--segmento-sombra)]" : "font-medium text-texto-2 hover:text-texto"
  }`;

export async function MusicAge({ ageYear, current, picked, hrefWith }: {
  ageYear: number;                 // año que se analiza
  current: number;
  picked: number;                  // año elegido en "Vuelve a un año" (segunda pestaña)
  hrefWith: (changes: Record<string, string | null>) => string;
}) {
  const [r, now] = await Promise.all([getReleaseYears(ageYear), getReleaseYears(current)]);
  const bars = ageBars(r.bins, ageYear);
  const max = Math.max(...bars.map((b) => b.pct), 0.0001);
  const span = bars.length;
  const x = (year: number) => ((Math.max(year, AGE_FROM) - AGE_FROM + 0.5) / span) * 100;
  const ticks = [AGE_FROM, 1985, 1995, 2005, 2015, ageYear].filter((t, i, a) => t <= ageYear && (i === a.length - 1 || ageYear - t >= 4));
  const coverage = r.known && r.plays ? Math.round((100 * r.known) / r.plays) : 0;
  const tabs = picked === current ? [current] : [current, picked];
  const aria =
    `Histograma del año de lanzamiento de lo que escuchaste en ${ageYear}, de ${AGE_FROM} o antes a ${ageYear}.` +
    (r.median ? ` Mediana: ${r.median}. ${r.nostalgia_pct} % de música de hace más de 10 años; ${r.fresh_pct} % salida ese mismo año.` : "");

  return (
    <section aria-labelledby="edad-h" className="flex min-w-0 flex-[1.4_1_560px] flex-col gap-3.5 rounded-[18px] bg-superficie p-4 md:rounded-panel md:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-[1_1_300px]">
          <h2 id="edad-h" className="text-[17px] font-bold tracking-[-0.02em] md:text-[22px]">¿De qué año es tu música?</h2>
          <p className="mt-1 max-w-[520px] text-[13px] leading-[1.45] text-texto-2 md:text-sm">
            {ageLine(ageYear, current, r.median, r.oldest, now.median)}
          </p>
        </div>
        {tabs.length > 1 && (
          <div role="group" aria-label="Año que se analiza" className={`${GROUP} w-full md:w-auto`}>
            {tabs.map((t) => (
              <Link
                key={t}
                href={hrefWith({ edad: t === current ? null : String(t) })}
                scroll={false}
                aria-current={t === ageYear ? "true" : undefined}
                className={pill(t === ageYear)}
              >
                En {t}
              </Link>
            ))}
          </div>
        )}
      </div>

      {r.median === null ? (
        <p className="text-sm text-texto-2">Sin datos suficientes.</p>
      ) : (
        <>
          <div className="grid grid-cols-3 gap-4 md:flex md:gap-8">
            <div>
              <div className="text-2xl font-extrabold leading-none tracking-[-0.03em] md:text-[30px]">{r.median}</div>
              <div className="mt-1 text-xs text-texto-2 md:text-[13px]">año mediano de lanzamiento</div>
            </div>
            <div>
              <div className="text-2xl font-extrabold leading-none tracking-[-0.03em] md:text-[30px]">{fmtInt(r.nostalgia_pct)} %</div>
              <div className="mt-1 text-xs text-texto-2 md:text-[13px]">nostalgia: música de hace más de 10 años</div>
            </div>
            <div>
              <div className="text-2xl font-extrabold leading-none tracking-[-0.03em] md:text-[30px]">{fmtInt(r.fresh_pct)} %</div>
              <div className="mt-1 text-xs text-texto-2 md:text-[13px]">salida ese mismo año</div>
            </div>
          </div>

          <div className="relative">
            <div role="img" aria-label={aria} className="flex h-[130px] items-end gap-px border-b border-eje md:h-40 md:gap-0.5">
              {bars.map((b) => (
                <div
                  key={b.y}
                  title={`${b.label}: ${b.pct.toLocaleString("es-ES", { maximumFractionDigits: 1 })} % de tus escuchas`}
                  className={`min-w-0 flex-1 rounded-t-[2px] ${b.y === ageYear ? "bg-acento" : "bg-barra-previa"}`}
                  style={{ height: b.pct > 0 ? `${Math.max(1.5, (b.pct / max) * 100)}%` : 0 }}
                />
              ))}
            </div>
            <div aria-hidden="true" className="absolute inset-y-0 border-l-2 border-dashed border-texto" style={{ left: `${x(r.median)}%` }} />
            <span
              aria-hidden="true"
              className={`absolute top-0 whitespace-nowrap text-xs font-bold ${x(r.median) > 70 ? "-translate-x-full pr-2" : "pl-2"}`}
              style={{ left: `${x(r.median)}%` }}
            >
              Mediana · {r.median}
            </span>
          </div>
          <div aria-hidden="true" className="relative h-[18px]">
            {ticks.map((t) => (
              <span
                key={t}
                className="absolute -translate-x-1/2 text-[11px] text-texto-2 md:text-xs"
                style={{ left: `${x(t)}%` }}
              >
                {t === AGE_FROM ? `≤${t}` : t}
              </span>
            ))}
          </div>
          <p className="text-xs text-texto-2">
            Con fecha de lanzamiento: {coverage} % de tus escuchas de {ageYear}.
          </p>
        </>
      )}
    </section>
  );
}

export function MusicAgeSkeleton() {
  return (
    <Loading label="el año de tu música">
      <Bone className="h-[400px] min-w-0 flex-[1.4_1_560px] rounded-panel" />
    </Loading>
  );
}
