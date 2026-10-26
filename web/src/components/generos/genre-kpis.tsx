// Indicadores de Géneros: variedad (Shannon, 0–100), macrogéneros que
// sonaron, microgéneros distintos y el género en auge (en «Siempre», tu
// género nº 1, porque no hay periodo anterior).
import { Bone, Loading } from "@/components/skeleton";
import { getGenreOverview } from "@/lib/data";
import { fmtInt } from "@/lib/format";
import { groupInfo } from "@/lib/genres";
import { groupShares, heardMacros, MACROS, risingGroup, topGroup, varietyBeatsText } from "@/lib/generos";
import type { GenrePeriod } from "@/lib/types";

const CARD = "flex flex-col gap-1 rounded-kpi bg-superficie p-3.5 md:gap-2 md:px-[22px] md:py-5";

function Card({ label, value, unit, note, small = false }: {
  label: string; value: string; unit?: string; note: React.ReactNode; small?: boolean;
}) {
  return (
    <div className={CARD}>
      <span className="text-xs font-medium text-texto-2 md:text-[13px]">{label}</span>
      <span className={`font-bold tracking-[-0.03em] ${small ? "text-[22px] leading-[1.2] md:text-[30px]" : "text-[26px] leading-[1.1] md:text-[38px] md:leading-[1.05]"}`}>
        {value}
        {unit && <span className="text-base font-semibold text-texto-2 md:text-xl">{unit}</span>}
      </span>
      <span className="text-xs text-texto-2 md:text-[13px]">{note}</span>
    </div>
  );
}

/** "▲ 6", "▼ 2", "= igual" (en negrita, con su texto para lectores de pantalla). */
function Delta({ cur, prev, unit = "" }: { cur: number; prev: number; unit?: string }) {
  const d = cur - prev;
  const text = d === 0 ? "= igual" : `${d > 0 ? "▲" : "▼"} ${fmtInt(Math.abs(d))}${unit}`;
  return <span className="font-semibold text-texto">{text}</span>;
}

export async function GenreKpis({ period, anchor, prevLabel }: {
  period: GenrePeriod;
  anchor: string;
  prevLabel: string | null;          // "en septiembre", "la semana anterior"…; nulo en «Siempre»
}) {
  const o = await getGenreOverview(period, anchor);
  const heard = heardMacros(o.mix_cur);
  const hasPrev = prevLabel !== null && Object.keys(o.mix_prev).length > 0;
  // En «Siempre» no se compara: todo el historial siempre es más variado que un mes suelto
  const beats = prevLabel === null ? null : varietyBeatsText(o.variety_beats, o.variety_grain);
  const rising = hasPrev ? risingGroup(o.mix_cur, o.mix_prev) : null;
  const risingRiser = rising ? o.groups.find((g) => g.group === rising.key)?.riser : null;
  const top = topGroup(o.mix_cur);
  const topPct = top ? Math.round(groupShares(o.mix_cur).find((s) => s.key === top)!.pct) : 0;

  return (
    <section aria-label="Indicadores de género" className="grid grid-cols-2 gap-2.5 md:grid-cols-[repeat(auto-fit,minmax(210px,1fr))] md:gap-4">
      <Card
        label="Variedad"
        value={o.variety_cur === null ? "—" : fmtInt(o.variety_cur)}
        unit=" / 100"
        note={
          o.variety_cur === null ? "sin escuchas" : (
            <>
              {hasPrev && o.variety_prev !== null && <><Delta cur={o.variety_cur} prev={o.variety_prev} /> · </>}
              {beats ?? "en todo tu historial"}
            </>
          )
        }
      />
      <Card label="Macrogéneros que sonaron" value={fmtInt(heard.n)} unit={` de ${MACROS.length}`} note={heard.missingText} />
      <Card
        label="Microgéneros distintos"
        value={fmtInt(o.micro_cur)}
        note={hasPrev ? <><Delta cur={o.micro_cur} prev={o.micro_prev} /> · {fmtInt(o.micro_prev)} {prevLabel}</> : "etiquetas de Last.fm"}
      />
      {hasPrev ? (
        <Card
          label="Género en auge"
          small
          value={rising ? groupInfo(rising.key).short : "Ninguno"}
          note={
            rising ? (
              <>
                <span className="font-semibold text-texto">▲ {rising.pts} {rising.pts === 1 ? "punto" : "puntos"}</span>
                {risingRiser ? ` · tirado por ${risingRiser.name}` : ""}
              </>
            ) : "ningún género sube"
          }
        />
      ) : (
        <Card label="Tu género nº 1" small value={top ? groupInfo(top).short : "—"} note={`${topPct} % de todas tus escuchas`} />
      )}
    </section>
  );
}

export function GenreKpisSkeleton() {
  return (
    <Loading label="los indicadores de género">
      <div className="grid grid-cols-2 gap-2.5 md:grid-cols-4 md:gap-4">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className={CARD}>
            <Bone className="h-3 w-24" />
            <Bone className="h-8 w-20 md:h-10" />
            <Bone className="h-3 w-36" />
          </div>
        ))}
      </div>
    </Loading>
  );
}
