// "Tu mezcla" (reparto por grupo de géneros, ahora y en el periodo anterior,
// con una fila por grupo que abre su ficha) y la ficha del grupo elegido:
// su peso ahora y desde 2017, su mejor trimestre, quién lo pone y sus
// microgéneros. Sin brillos ni fondos de color: el color del grupo solo va en
// su cuadradito y en las barras.
import Link from "next/link";

import { Artwork } from "@/components/artwork";
import { Bone, Loading } from "@/components/skeleton";
import { StackedBar } from "@/components/stacked-bar";
import { TruncText } from "@/components/trunc-text";
import { getGenreFranjas, getGenreOverview } from "@/lib/data";
import { fmtInt } from "@/lib/format";
import { GROUPS, groupInfo, groupOf, type GenreGroup } from "@/lib/genres";
import { franjaShares, groupInsight, groupShares, ptsText, quarterLabel, topGroup } from "@/lib/generos";
import type { GenrePeriod } from "@/lib/types";

const PANEL = "flex min-w-0 flex-col gap-4 rounded-[18px] bg-superficie p-4 md:rounded-panel md:gap-[18px] md:p-6";
const H3 = "text-xs font-semibold uppercase tracking-[0.06em] text-texto-2";

export async function MixAndDetail({ period, anchor, selected, curLabel, prevLabel, periodLabel, firstYear, hrefWith }: {
  period: GenrePeriod;
  anchor: string;
  selected: GenreGroup;
  curLabel: string;              // "Octubre"
  prevLabel: string | null;      // "Septiembre"; nulo en «Siempre»
  periodLabel: string;           // "de octubre", "de siempre"…
  firstYear: number;
  hrefWith: (changes: Record<string, string | null>) => string;
}) {
  const [o, franjas] = await Promise.all([getGenreOverview(period, anchor), getGenreFranjas(period, anchor)]);
  const cur = groupShares(o.mix_cur);
  const prev = groupShares(o.mix_prev);
  const hasPrev = prevLabel !== null && prev.some((p) => p.plays > 0);
  const all = prevLabel === null;

  // Ficha del grupo elegido
  const info = groupInfo(selected);
  const g = o.groups.find((x) => x.group === selected)!;
  const curPct = cur.find((x) => x.key === selected)!.pct;
  const prevPct = prev.find((x) => x.key === selected)!.pct;
  const everPct = o.ever_total ? (100 * g.ever) / o.ever_total : 0;
  const groupPlays = cur.find((x) => x.key === selected)!.plays;
  const insight = groupInsight({
    // Con periodo anterior se compara aunque no tuviera escuchas (así sale «se coloca en el nº 1»)
    group: selected, curPct, prevPct: all ? null : prevPct,
    isTop: topGroup(o.mix_cur) === selected, prevTop: topGroup(o.mix_prev),
    topArtist: g.artists[0] ?? null, groupPlays, franjas: franjaShares(franjas), periodLabel,
  });
  // En «Resto», qué macrogéneros hay dentro
  const breakdown = selected === "resto"
    ? Object.entries(o.mix_cur).filter(([m, n]) => groupOf(m) === "resto" && n > 0)
        .map(([m, n]) => ({ name: m, pct: groupPlays ? (100 * n) / groupPlays : 0 }))
        .sort((a, b) => b.pct - a.pct)
    : [];

  return (
    <div className="flex flex-wrap items-stretch gap-3 md:gap-4">
      <section aria-labelledby="mix-h" className={`${PANEL} flex-[1.25_1_520px]`}>
        <div>
          <h2 id="mix-h" className="text-[17px] font-bold tracking-[-0.02em] md:text-[22px]">Tu mezcla</h2>
          <p className="mt-1 text-[13px] text-texto-2 md:text-sm">Reparto de escuchas por género. Elige uno para ver su detalle.</p>
        </div>
        <div className="flex flex-col gap-2.5">
          <div className="flex items-center gap-3">
            <span className="w-[76px] flex-none text-[13px] font-semibold md:w-[84px]">{curLabel}</span>
            <div className="min-w-0 flex-1">
              <StackedBar segments={cur.map((s) => ({ key: s.key, pct: s.pct }))} label={curLabel} dimOthersThan={selected} />
            </div>
          </div>
          {hasPrev && (
            <div className="flex items-center gap-3">
              <span className="w-[76px] flex-none text-[13px] text-texto-2 md:w-[84px]">{prevLabel}</span>
              <div className="min-w-0 flex-1">
                <StackedBar segments={prev.map((s) => ({ key: s.key, pct: s.pct }))} label={prevLabel!} height={20} dimOthersThan={selected} />
              </div>
            </div>
          )}
        </div>
        <ul className="m-0 flex list-none flex-col p-0">
          {GROUPS.map((x, i) => {
            const on = x.key === selected;
            return (
              <li key={x.key} className="border-t border-divisor">
                <Link
                  href={hrefWith({ g: x.key })}
                  scroll={false}
                  aria-current={on ? "true" : undefined}
                  className={`my-0.5 flex min-h-11 items-center gap-3 rounded-[10px] px-2.5 py-1.5 text-texto no-underline ${on ? "bg-elevado" : "hover:bg-elevado"}`}
                >
                  <span aria-hidden="true" className="size-3 flex-none rounded" style={{ background: x.color }} />
                  <span className={`min-w-0 flex-1 truncate text-[15px] ${on ? "font-bold" : "font-medium"}`}>
                    {/* En móvil, el nombre corto (no cabe el largo) */}
                    <span className="md:hidden">{x.short}</span>
                    <span className="max-md:hidden">{x.label}</span>
                  </span>
                  <span className="w-[52px] flex-none text-right text-[15px] font-bold">{Math.round(cur[i].pct)} %</span>
                  {hasPrev && (
                    <span className="w-[72px] flex-none text-right text-[13px] text-texto-2 md:w-[92px]">{ptsText(cur[i].pct, prev[i].pct)}</span>
                  )}
                </Link>
              </li>
            );
          })}
        </ul>
      </section>

      <section aria-labelledby="det-h" aria-live="polite" className={`${PANEL} flex-[1_1_400px]`}>
        <div>
          <span className={H3}>Género</span>
          <h2 id="det-h" className="mt-1.5 flex items-center gap-2.5 text-2xl font-extrabold leading-[1.08] tracking-[-0.03em] md:text-[30px]">
            <span aria-hidden="true" className="size-3 flex-none rounded" style={{ background: info.color }} />
            {info.label}
          </h2>
          {insight && <p className="mt-2 text-sm leading-[1.45] text-texto-2">{insight}</p>}
        </div>
        {/* En móvil, las cifras en una fila */}
        <div className={`grid gap-3 md:flex md:flex-wrap md:gap-7 ${all ? "grid-cols-2" : "grid-cols-3"}`}>
          {!all && (
            <div>
              <div className="text-[22px] font-extrabold leading-none tracking-[-0.03em] md:text-[30px]">{Math.round(curPct)} %</div>
              <div className="mt-1 text-xs text-texto-2 md:text-[13px]">{periodLabel}</div>
            </div>
          )}
          <div>
            <div className="text-[22px] font-extrabold leading-none tracking-[-0.03em] md:text-[30px]">{Math.round(everPct)} %</div>
            <div className="mt-1 text-xs text-texto-2 md:text-[13px]">desde {firstYear}</div>
          </div>
          {g.peak && (
            <div title={`${g.peak.pct} % de tus escuchas de ese trimestre`}>
              <div className="text-[22px] font-extrabold leading-none tracking-[-0.03em] md:text-[30px]">{quarterLabel(g.peak.quarter)}</div>
              <div className="mt-1 text-xs text-texto-2 md:text-[13px]">su mejor momento ({g.peak.pct} %)</div>
            </div>
          )}
        </div>

        {breakdown.length > 0 && (
          <div className="flex flex-col gap-2.5">
            <h3 className={H3}>Qué hay dentro</h3>
            {breakdown.map((b) => (
              <div key={b.name} className="flex items-center gap-3 text-sm">
                <span className="w-[150px] flex-none truncate md:w-[190px]" title={b.name}>{b.name}</span>
                <span aria-hidden="true" className="h-2 flex-1 overflow-hidden rounded bg-elevado">
                  <span className="block h-full bg-genero-resto" style={{ width: `${b.pct}%` }} />
                </span>
                <span className="w-10 flex-none text-right font-semibold">{Math.round(b.pct)} %</span>
              </div>
            ))}
          </div>
        )}

        {g.artists.length > 0 && (
          <div className="flex flex-col gap-2.5">
            <h3 className={H3}>Quién lo pone</h3>
            <ol className="m-0 flex list-none flex-col gap-2.5 p-0">
              {g.artists.map((a) => (
                <li key={a.artist_key} className="flex items-center gap-3">
                  <Artwork src={a.image} alt={`${a.has_photo ? "Foto" : "Imagen"} de ${a.name}`} name={a.name} width={44} height={44} className="size-11 flex-none rounded-full" />
                  <TruncText text={a.name} className="min-w-0 flex-1 text-[15px] font-semibold" />
                  <span className="flex-none text-[13px] text-texto-2"><span className="font-bold text-texto">{fmtInt(a.plays)}</span> escuchas</span>
                </li>
              ))}
            </ol>
          </div>
        )}

        {g.micro.length > 0 && (
          <div className="flex flex-col gap-2.5">
            <h3 className={H3}>Sus microgéneros</h3>
            <ul className="m-0 flex list-none flex-wrap gap-2 p-0">
              {g.micro.map((t) => (
                <li key={t} className="rounded-full bg-elevado px-3 py-[7px] text-[13px] font-medium">{t}</li>
              ))}
            </ul>
          </div>
        )}
      </section>
    </div>
  );
}

export function MixAndDetailSkeleton() {
  return (
    <Loading label="tu mezcla de géneros">
      <div className="flex flex-wrap gap-3 md:gap-4">
        <Bone className="h-[520px] min-w-0 flex-[1.25_1_520px] rounded-panel" />
        <Bone className="h-[520px] min-w-0 flex-[1_1_400px] rounded-panel" />
      </div>
    </Loading>
  );
}
