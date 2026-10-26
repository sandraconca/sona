// "Tus géneros a lo largo de los años": río (streamgraph) de escuchas por
// trimestre y grupo de géneros desde 2017, en escuchas o en porcentaje.
// Se dibuja en el servidor como SVG; d3-shape solo calcula el apilado y las
// curvas (sin librería de gráficos). Encima, las eras de Viaje en el tiempo
// con sus nombres reales y una línea discontinua donde empieza cada una.
// Accesible: aria-label con el resumen, texto emergente por banda y una tabla
// oculta con el % de cada grupo por año. En móvil, se desliza en horizontal.
import { area, curveBasis, stack, stackOffsetExpand, stackOffsetSilhouette, stackOrderNone } from "d3-shape";
import Link from "next/link";

import { ScrollRow } from "@/components/scroll-row";
import { Bone, Loading } from "@/components/skeleton";
import { getEras, getGenreRiver } from "@/lib/data";
import { GROUPS, groupInfo, type GenreGroup } from "@/lib/genres";
import { quarterLabel } from "@/lib/generos";
import { monthYearShort } from "@/lib/viaje";

const W = 1000;
const H = 300;
// Orden de las bandas de abajo arriba (el del mockup: los grandes en el centro)
const ORDER: GenreGroup[] = ["resto", "folk", "rock", "indie", "pop", "electronica", "latina"];

/** Meses entre dos fechas "AAAA-MM-DD" (con fracción de mes). */
function months(from: string, to: string): number {
  const [y1, m1, d1] = from.split("-").map(Number);
  const [y2, m2, d2] = to.split("-").map(Number);
  return (y2 - y1) * 12 + (m2 - m1) + (d2 - d1) / 31;
}

/** Primer día del trimestre de una fecha. */
function currentQuarter(iso: string): string {
  const [y, m] = iso.split("-").map(Number);
  return `${y}-${String(Math.floor((m - 1) / 3) * 3 + 1).padStart(2, "0")}-01`;
}

const GROUP = "flex rounded-full bg-elevado p-[3px]";
const pill = (on: boolean) =>
  `flex min-h-[38px] flex-1 items-center justify-center rounded-full px-4 text-[13px] no-underline md:flex-none ${
    on ? "bg-segmento-activo font-semibold text-texto shadow-[var(--segmento-sombra)]" : "font-medium text-texto-2 hover:text-texto"
  }`;

export async function River({ today, mode, selected, hrefWith }: {
  today: string;
  mode: "abs" | "pct";
  selected: GenreGroup;
  hrefWith: (changes: Record<string, string | null>) => string;
}) {
  const [rows, eras] = await Promise.all([getGenreRiver(today), getEras()]);
  const quarters = [...new Set(rows.map((r) => r.quarter))].sort();
  const n = quarters.length;
  const data = quarters.map((q) => {
    const row: Record<string, number> = {};
    for (const g of ORDER) row[g] = 0;
    for (const r of rows) if (r.quarter === q) row[r.grp] += r.plays;
    return row;
  });

  const series = stack<Record<string, number>>()
    .keys(ORDER)
    .order(stackOrderNone)
    .offset(mode === "pct" ? stackOffsetExpand : stackOffsetSilhouette)(data);
  const lo = Math.min(...series.flatMap((s) => s.map((p) => p[0])));
  const hi = Math.max(...series.flatMap((s) => s.map((p) => p[1])));
  const pad = mode === "pct" ? 0 : (hi - lo) * 0.03;
  const y = (v: number) => H - ((v - (lo - pad)) / (hi + pad - (lo - pad))) * H;
  const x = (i: number) => (n > 1 ? (i / (n - 1)) * W : W / 2);
  const band = area<[number, number]>()
    .x((_, i) => x(i))
    .y0((p) => y(p[0]))
    .y1((p) => y(p[1]))
    .curve(curveBasis);

  // Una fecha → posición en % del ancho (cada trimestre se dibuja en su centro)
  const first = quarters[0];
  const pos = (iso: string) => {
    const idx = months(first, iso) / 3 - 0.5;
    return (Math.min(Math.max(idx, 0), n - 1) / Math.max(n - 1, 1)) * 100;
  };
  const marks = eras.map((e, i) => {
    const end = e.to ?? today;
    const mid = (pos(e.from) + pos(end)) / 2;
    return {
      key: e.from, name: e.name, sub: `${monthYearShort(e.from)} – ${e.to ? monthYearShort(e.to) : "hoy"}`,
      x: mid, start: i === 0 ? null : pos(e.from),
    };
  });
  const firstYear = Number(first.slice(0, 4));
  const lastYear = Number(today.slice(0, 4));
  const ticks = Array.from({ length: lastYear - firstYear }, (_, k) => firstYear + 1 + k).map((yr) => ({ yr, x: pos(`${yr}-01-01`) }));

  // Resumen y tabla por año para lectores de pantalla
  const byYear = new Map<number, Record<string, number>>();
  for (const r of rows) {
    const yr = Number(r.quarter.slice(0, 4));
    const m = byYear.get(yr) ?? {};
    m[r.grp] = (m[r.grp] ?? 0) + r.plays;
    byYear.set(yr, m);
  }
  const years = [...byYear.keys()].sort();
  const pctOf = (m: Record<string, number>, g: string) => {
    const t = Object.values(m).reduce((a, b) => a + b, 0);
    return t ? Math.round((100 * (m[g] ?? 0)) / t) : 0;
  };
  const leaders = years.map((yr) => {
    const m = byYear.get(yr)!;
    const top = GROUPS.filter((g) => g.key !== "resto").sort((a, b) => (m[b.key] ?? 0) - (m[a.key] ?? 0))[0];
    return `${yr}: ${top.short.toLowerCase()} (${pctOf(m, top.key)} %)`;
  });
  const aria =
    `Río con tus escuchas por género y trimestre, de ${quarterLabel(first)} a ${quarterLabel(quarters[n - 1])}` +
    `${mode === "pct" ? ", en porcentaje" : ""}. Género que más sonó cada año: ${leaders.join("; ")}. ` +
    `Eras: ${eras.map((e) => `${e.name} (${monthYearShort(e.from)} – ${e.to ? monthYearShort(e.to) : "hoy"})`).join(", ")}.`;

  return (
    <section aria-labelledby="rio-h" className="flex flex-col gap-4 rounded-[18px] bg-superficie p-4 md:rounded-panel md:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-[1_1_320px]">
          <h2 id="rio-h" className="text-[17px] font-bold tracking-[-0.02em] md:text-[22px]">Tus géneros a lo largo de los años</h2>
          <p className="mt-1 text-[13px] text-texto-2 md:text-sm">
            {mode === "pct"
              ? `Qué parte de tus escuchas fue de cada género, trimestre a trimestre desde ${monthYearShort(first)}.`
              : `Escuchas por trimestre desde ${monthYearShort(first)}. El grosor de cada banda es lo que escuchaste de ese género.`}
          </p>
        </div>
        <div role="group" aria-label="Escala del gráfico" className={`${GROUP} w-full md:w-auto`}>
          <Link href={hrefWith({ rio: null })} scroll={false} aria-current={mode === "abs" ? "true" : undefined} className={pill(mode === "abs")}>Escuchas</Link>
          <Link href={hrefWith({ rio: "pct" })} scroll={false} aria-current={mode === "pct" ? "true" : undefined} className={pill(mode === "pct")}>Porcentaje</Link>
        </div>
      </div>

      <ScrollRow label="Río de géneros (se desplaza en horizontal)" className="-mx-4 px-4 md:mx-0 md:px-0">
        <div className="relative min-w-[760px] pt-11">
          {/* Eras: nombre y fechas encima de cada tramo */}
          {marks.map((m, i) => (
            <div
              key={m.key}
              aria-hidden="true"
              className="absolute top-0 flex flex-col gap-0.5 whitespace-nowrap"
              style={{
                left: `${m.x}%`,
                transform: i === marks.length - 1 && m.x > 85 ? "translateX(-100%)" : i === 0 && m.x < 15 ? "none" : "translateX(-50%)",
                alignItems: i === marks.length - 1 && m.x > 85 ? "flex-end" : i === 0 && m.x < 15 ? "flex-start" : "center",
              }}
            >
              <span className="text-xs font-bold">{m.name}</span>
              <span className="text-xs text-texto-2">{m.sub}</span>
            </div>
          ))}
          <div className="relative">
            <svg role="img" aria-label={aria} viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="block h-[220px] w-full md:h-[300px]">
              {series.map((s) => {
                const g = groupInfo(s.key as GenreGroup);
                return (
                  <path
                    key={s.key}
                    d={band(s as unknown as [number, number][]) ?? ""}
                    fill={g.color}
                    opacity={s.key === selected ? 1 : 0.32}
                  >
                    <title>{g.label}</title>
                  </path>
                );
              })}
            </svg>
            {/* Dónde empieza cada era (línea neutra, discontinua) */}
            {marks.filter((m) => m.start !== null).map((m) => (
              <div key={m.key} aria-hidden="true" className="absolute inset-y-0 border-l border-dashed border-texto-2 opacity-60" style={{ left: `${m.start}%` }} />
            ))}
          </div>
          <div aria-hidden="true" className="relative mt-2 h-[22px] border-t border-eje">
            {ticks.map((t) => (
              <span key={t.yr} className="absolute top-1.5 -translate-x-1/2 text-xs text-texto-2" style={{ left: `${t.x}%` }}>{t.yr}</span>
            ))}
          </div>
        </div>
      </ScrollRow>

      <ul aria-hidden="true" className="m-0 flex list-none flex-wrap gap-x-[18px] gap-y-1.5 p-0">
        {GROUPS.map((g) => (
          <li key={g.key} className={`flex items-center gap-2 text-[13px] ${g.key === selected ? "font-semibold text-texto" : "text-texto-2"}`}>
            <span className="size-2.5 rounded-[3px]" style={{ background: g.color }} />
            <span className="md:hidden">{g.short}</span>
            <span className="max-md:hidden">{g.label}</span>
          </li>
        ))}
      </ul>
      {quarters[n - 1] === currentQuarter(today) && (
        <p className="text-xs text-texto-2">El último trimestre ({quarterLabel(quarters[n - 1])}) está en curso.</p>
      )}

      {/* La tabla va dentro de un div sr-only: una <table> no respeta el ancho de 1 px y desbordaría la página */}
      <div className="sr-only">
        <table>
          <caption>Porcentaje de tus escuchas de cada género, por año</caption>
          <thead>
            <tr><th scope="col">Año</th>{GROUPS.map((g) => <th key={g.key} scope="col">{g.label}</th>)}</tr>
          </thead>
          <tbody>
            {years.map((yr) => (
              <tr key={yr}><th scope="row">{yr}</th>{GROUPS.map((g) => <td key={g.key}>{pctOf(byYear.get(yr)!, g.key)} %</td>)}</tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export function RiverSkeleton() {
  return (
    <Loading label="el río de géneros">
      <Bone className="h-[440px] rounded-panel" />
    </Loading>
  );
}
