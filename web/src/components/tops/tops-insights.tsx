// Tres datos destacados del ranking, en cápsulas: la racha del nº 1, las
// novedades del top 10 y cuánto suma el top 10 de tus escuchas.
import { Bone, Loading } from "@/components/skeleton";
import { getTopInsights } from "@/lib/data";
import { fmtDec1 } from "@/lib/format";
import { leaderInsight, newInsight } from "@/lib/tops";
import type { PeriodKey, TopEntity } from "@/lib/types";

export async function TopsInsights({ entity, period, anchor }: { entity: TopEntity; period: PeriodKey; anchor: string }) {
  const ins = await getTopInsights(entity, period, anchor);
  if (!ins.leader_name) return null; // sin escuchas en el periodo: nada que destacar

  const items = [
    { ...leaderInsight(period, ins.leader_name, ins.leader_streak), dot: "bg-acento" },
    { ...newInsight(entity, ins.new_in_top10), dot: "bg-calor-2" },
    { strong: "Tu top 10", rest: `suma el ${fmtDec1(ins.top10_share)} % de tus escuchas`, dot: "bg-barra-previa" },
  ];

  return (
    // En móvil se deslizan en horizontal (una sola fila) para que el nº 1
    // aparezca antes; tabIndex permite desplazarlos también con el teclado.
    <ul
      aria-label="Datos destacados"
      tabIndex={0}
      className="sin-scrollbar -mx-4 flex gap-2 overflow-x-auto px-4 md:mx-0 md:flex-wrap md:overflow-visible md:px-0"
    >
      {items.map((i) => (
        <li key={i.rest} className="flex min-h-10 flex-none items-center gap-2.5 whitespace-nowrap rounded-full bg-superficie px-4 py-2 text-[13px] text-texto-2 md:text-sm">
          <span aria-hidden="true" className={`size-2 flex-none rounded-full ${i.dot}`} />
          <span>
            <span className="font-semibold text-texto">{i.strong}</span> {i.rest}
          </span>
        </li>
      ))}
    </ul>
  );
}

export function TopsInsightsSkeleton() {
  return (
    <Loading label="los datos destacados">
      <div className="flex flex-wrap gap-2">
        <Bone className="h-10 w-72 rounded-full" />
        <Bone className="h-10 w-52 rounded-full" />
        <Bone className="h-10 w-64 rounded-full" />
      </div>
    </Loading>
  );
}
