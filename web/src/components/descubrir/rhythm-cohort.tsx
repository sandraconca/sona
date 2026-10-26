// "Ritmo de descubrimiento" (artistas nuevos por mes, 12 meses) y
// "¿Se quedan?" (qué pasó con lo que descubriste el año anterior).
import { Artwork } from "@/components/artwork";
import { Bone, Loading } from "@/components/skeleton";
import { TruncText } from "@/components/trunc-text";
import { artistAlt } from "@/lib/images";
import { getDiscoveryCohort, getDiscoveryRhythm } from "@/lib/data";
import { fmtInt } from "@/lib/format";
import { shortMonth } from "@/lib/obsession";
import { monthYearLong } from "@/lib/period";

const PANEL = "flex min-w-0 flex-col gap-3.5 rounded-[18px] bg-superficie p-4 md:rounded-panel md:p-6";
const MONTH_NAMES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
  "noviembre", "diciembre"];

export async function Rhythm({ anchor, today }: { anchor: string; today: string }) {
  const rows = await getDiscoveryRhythm(anchor);
  const max = Math.max(1, ...rows.map((r) => r.n));
  const lastIsCurrent = rows.at(-1)?.month.slice(0, 7) === today.slice(0, 7);
  const year = Number(anchor.slice(0, 4));
  // Los dos meses con más descubrimientos (sin contar el que está en curso)
  const done = lastIsCurrent ? rows.slice(0, -1) : rows;
  const top = [...done].sort((a, b) => b.n - a.n).slice(0, 2).sort((a, b) => a.month.localeCompare(b.month));
  const topText = top.map((r) => MONTH_NAMES[Number(r.month.slice(5, 7)) - 1]).join(" y ");
  const aria =
    `Artistas nuevos por mes, de ${monthYearLong(rows[0].month)} a ${monthYearLong(rows.at(-1)!.month)}: ` +
    rows.map((r) => `${shortMonth(r.month, year)} ${r.n}`).join(", ") + (lastIsCurrent ? ". El último mes está en curso." : ".");

  return (
    <section aria-labelledby="ritmo-h" className={`${PANEL} flex-[1.3_1_520px]`}>
      <div>
        <h2 id="ritmo-h" className="text-[17px] font-bold tracking-[-0.02em] md:text-[22px]">Ritmo de descubrimiento</h2>
        <p className="mt-1 text-[13px] text-texto-2 md:text-sm">Artistas nuevos cada mes. Donde más descubriste: {topText}.</p>
      </div>
      <div role="img" aria-label={aria} className="flex h-[150px] items-end gap-1.5 border-b border-eje px-1 md:h-[210px] md:gap-2.5">
        {rows.map((r, i) => {
          const cur = lastIsCurrent && i === rows.length - 1;
          return (
            <div key={r.month} className="flex h-full min-w-0 flex-1 flex-col items-center justify-end gap-1">
              <span className={`text-[11px] md:text-xs ${cur ? "font-bold text-texto" : "font-medium text-texto-2"}`}>{r.n}</span>
              <div
                title={`${monthYearLong(r.month)}: ${r.n} artistas nuevos${cur ? " (en curso)" : ""}`}
                className={`w-full max-w-[38px] rounded-t-md rounded-b-[2px] ${cur ? "bg-acento" : "bg-barra-previa"}`}
                style={{ height: `${Math.max(2, Math.round((r.n / max) * 100))}%` }}
              />
            </div>
          );
        })}
      </div>
      <div aria-hidden="true" className="flex gap-1.5 px-1 md:gap-2.5">
        {rows.map((r, i) => (
          <span key={r.month} className={`min-w-0 flex-1 text-center text-[11px] md:text-xs ${lastIsCurrent && i === rows.length - 1 ? "font-bold text-texto" : "text-texto-2"}`}>
            {MONTH_NAMES[Number(r.month.slice(5, 7)) - 1].slice(0, 3)}
          </span>
        ))}
      </div>
      {lastIsCurrent && (
        <p className="text-xs text-texto-2">
          {MONTH_NAMES[Number(today.slice(5, 7)) - 1].replace(/^./, (c) => c.toUpperCase())} aún no ha terminado: su barra (en rojo) es lo que llevas hasta hoy.
        </p>
      )}
    </section>
  );
}

export async function Cohort({ year }: { year: number }) {
  const c = await getDiscoveryCohort(year);
  const steps = [
    { label: `Descubiertos en ${year}`, n: c.n },
    { label: "Los volviste a poner otro día", n: c.again },
    { label: `Siguen sonando en ${year + 1}`, n: c.next_year },
    { label: "Llegaron a tu top 50 anual", n: c.top50, accent: true },
  ];
  return (
    <section aria-labelledby="quedan-h" className={`${PANEL} flex-[1_1_400px] gap-4`}>
      <div>
        <h2 id="quedan-h" className="text-[17px] font-bold tracking-[-0.02em] md:text-[22px]">¿Se quedan?</h2>
        <p className="mt-1 text-[13px] text-texto-2 md:text-sm">Qué pasó con los {fmtInt(c.n)} artistas que descubriste en {year}.</p>
      </div>
      <ol className="m-0 flex list-none flex-col gap-3 p-0">
        {steps.map((s) => {
          const pct = c.n ? (100 * s.n) / c.n : 0;
          return (
            <li key={s.label} className="flex flex-col gap-1.5">
              <span className="flex justify-between gap-2.5 text-sm">
                <span>{s.label}</span>
                <span>
                  <span className="font-bold">{fmtInt(s.n)}</span>{" "}
                  <span className="text-texto-2">· {fmtInt(Math.round(pct))} %</span>
                </span>
              </span>
              <span aria-hidden="true" className="block h-3.5 overflow-hidden rounded-[5px] bg-elevado">
                <span className={`block h-full rounded-[5px] ${s.accent ? "bg-acento" : "bg-barra-previa"}`} style={{ width: `${Math.max(pct, s.n ? 1.5 : 0)}%` }} />
              </span>
            </li>
          );
        })}
      </ol>
      {c.crushes.length > 0 && (
        <div className="flex flex-col gap-2.5 border-t border-divisor pt-3.5">
          <h3 className="text-xs font-semibold uppercase tracking-[0.06em] text-texto-2">Flechazos que llegaron a tu top</h3>
          <ul className="m-0 flex list-none flex-wrap gap-3.5 p-0">
            {c.crushes.map((x) => (
              <li key={x.artist_key} className="flex min-w-0 items-center gap-2.5">
                <Artwork src={x.image_sm} alt={artistAlt(x.name, x.image_sm)} name={x.name} width={40} height={40} className="size-10 flex-none rounded-full" />
                <span className="flex min-w-0 flex-col">
                  <TruncText text={x.name} className="text-sm font-semibold" />
                  <span className="text-xs text-texto-2">{shortMonth(x.first_day.slice(0, 7) + "-01", 0)} → nº {x.rank} en {year + 1}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

export function RhythmCohortSkeleton() {
  return (
    <Loading label="el ritmo de descubrimiento">
      <div className="flex flex-wrap gap-3 md:gap-4">
        <Bone className="h-[320px] min-w-0 flex-[1.3_1_520px] rounded-panel" />
        <Bone className="h-[320px] min-w-0 flex-[1_1_400px] rounded-panel" />
      </div>
    </Loading>
  );
}
