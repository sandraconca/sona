// Indicadores de Descubrir: artistas nuevos, escuchas a lo nuevo, cuántos se
// quedaron y el índice mainstream (con su etiqueta en palabras y la
// comparación con el año anterior).
import { Bone, Loading } from "@/components/skeleton";
import { getDiscoveryKpis } from "@/lib/data";
import { mainstreamLabel } from "@/lib/discover";
import { deltaAbs, fmtInt } from "@/lib/format";
import { monthYearLong, prevPeriodLabel } from "@/lib/period";
import type { PeriodKey } from "@/lib/types";

const CARD = "flex flex-col gap-1 rounded-kpi bg-superficie p-3.5 md:gap-2 md:px-[22px] md:py-5";

function Card({ label, value, unit, note }: { label: string; value: string; unit?: string; note: React.ReactNode }) {
  return (
    <div className={CARD}>
      <span className="text-xs font-medium text-texto-2 md:text-[13px]">{label}</span>
      <span className="text-[26px] font-bold leading-[1.1] tracking-[-0.03em] md:text-[38px] md:leading-[1.05]">
        {value}
        {unit && <span className="text-base font-semibold text-texto-2 md:text-xl">{unit}</span>}
      </span>
      <span className="text-xs text-texto-2 md:text-[13px]">{note}</span>
    </div>
  );
}

export async function DiscoverKpis({ period, anchor, today }: { period: PeriodKey; anchor: string; today: string }) {
  const k = await getDiscoveryKpis(period, anchor);
  const dNew = deltaAbs(k.new_cur, k.new_prev);
  const shareDelta = k.share_new_cur !== null && k.share_new_prev !== null ? k.share_new_cur - k.share_new_prev : null;
  const ms = k.mainstream_cur;
  const msDelta = ms !== null && k.mainstream_prev_year !== null ? ms - k.mainstream_prev_year : null;
  const month = monthYearLong(k.cohort_month).split(" de ")[0];
  // «Se quedaron»: con menos de 10 descubrimientos un % engaña (1 de 5 = 20 %):
  // se muestra la fracción. El nº que se quedó sale del % redondeado; con
  // n < 10 el error es < 0,05, así que el redondeo da el número exacto.
  const stayed = k.cohort_stayed_pct === null ? null : Math.round((k.cohort_stayed_pct * k.cohort_n) / 100);
  const stayedValue =
    k.cohort_stayed_pct === null ? "—" : k.cohort_n < 10 ? `${stayed} de ${k.cohort_n}` : `${fmtInt(k.cohort_stayed_pct)} %`;

  return (
    <section aria-label="Indicadores de descubrimiento" className="grid grid-cols-2 gap-2.5 md:grid-cols-[repeat(auto-fit,minmax(210px,1fr))] md:gap-4">
      <Card
        label="Artistas nuevos"
        value={fmtInt(k.new_cur)}
        note={
          <>
            <span className="font-semibold text-texto" aria-hidden="true">{dNew.text}</span>
            <span className="sr-only">{dNew.sr}</span>
            <span className="max-md:hidden"> · {fmtInt(k.new_prev)} {prevPeriodLabel(period, anchor, today)}</span>
          </>
        }
      />
      <Card
        label="Escuchas a lo nuevo"
        value={k.share_new_cur === null ? "—" : `${fmtInt(k.share_new_cur)} %`}
        note={
          shareDelta === null ? "de lo que escuchaste" : (
            <>
              <span className="font-semibold text-texto">
                {shareDelta === 0 ? "= igual" : `${shareDelta > 0 ? "▲" : "▼"} ${Math.abs(shareDelta)} ${Math.abs(shareDelta) === 1 ? "pt" : "pts"}`}
              </span>
              <span className="max-md:hidden"> · {fmtInt(k.share_new_prev)} % antes</span>
            </>
          )
        }
      />
      <Card
        label="Se quedaron"
        value={stayedValue}
        note={
          k.cohort_n
            ? k.cohort_n < 10
              ? `descubiertos en ${month} y repetidos ${stayed === 1 ? "sigue" : "siguen"} sonando`
              : `de los ${fmtInt(k.cohort_n)} de ${month} que volviste a poner siguen sonando`
            : k.cohort_all ? `en ${month} no repetiste ningún descubrimiento` : `no descubriste nada en ${month}`
        }
      />
      <Card
        label="Índice mainstream"
        value={ms === null ? "—" : fmtInt(ms)}
        unit=" / 100"
        note={
          ms === null ? "sin datos de oyentes" : (
            <>
              <span className="font-semibold text-texto">{mainstreamLabel(ms)}</span>
              {msDelta !== null && (
                <span className="max-md:hidden">
                  {" "}· {msDelta > 0 ? `▲ ${msDelta}` : msDelta < 0 ? `▼ ${-msDelta}` : "="} frente a {k.prev_year}
                </span>
              )}
            </>
          )
        }
      />
    </section>
  );
}

export function DiscoverKpisSkeleton() {
  return (
    <Loading label="los indicadores de descubrimiento">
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
