// "Hitos": qué sonaba en tu escucha nº 1, 1.000, 10.000, 25.000… y cuándo
// llegará la siguiente al ritmo de los últimos 90 días. Línea de tiempo
// vertical: el último hito, en el color de acento; el próximo, con un aro
// discontinuo.
import { Bone, Loading } from "@/components/skeleton";
import { TruncText } from "@/components/trunc-text";
import { getMilestones } from "@/lib/data";
import { fmtInt } from "@/lib/format";
import { madridToday } from "@/lib/period";
import { monthYearShort, shortDate } from "@/lib/viaje";

export async function Milestones() {
  const m = await getMilestones();
  const items = [
    ...m.reached.map((r, i) => ({
      key: String(r.mark),
      label: r.mark === 1 ? "Primera escucha" : fmtInt(r.mark),
      // La hora es UTC: se pasa a la fecha de Madrid
      when: shortDate(madridToday(new Date(r.at))),
      text: `«${r.name}» · ${r.artist_name}`,
      kind: i === m.reached.length - 1 ? ("last" as const) : ("past" as const),
    })),
    {
      key: "next",
      label: fmtInt(m.next.mark),
      when: m.next.eta ? `hacia ${monthYearShort(m.next.eta)}` : "",
      text: m.next.per_day > 0 ? `Al ritmo actual de ${fmtInt(m.next.per_day)} escuchas al día` : "Sin escuchas recientes",
      kind: "next" as const,
    },
  ];

  return (
    <section aria-labelledby="hitos-h" className="flex min-w-0 flex-[1_1_380px] flex-col gap-3.5 rounded-[18px] bg-superficie p-4 md:rounded-panel md:p-6">
      <div>
        <h2 id="hitos-h" className="text-[17px] font-bold tracking-[-0.02em] md:text-[22px]">Hitos</h2>
        <p className="mt-1 text-[13px] text-texto-2 md:text-sm">Qué sonaba en cada número redondo.</p>
      </div>
      <ol className="m-0 flex list-none flex-col p-0">
        {items.map((it, i) => (
          <li key={it.key} className="flex items-stretch gap-3.5">
            <span aria-hidden="true" className="flex w-3.5 flex-none flex-col items-center">
              <span
                className={`mt-1 size-3 rounded-full ${
                  it.kind === "next" ? "border-2 border-dashed border-texto-2" : it.kind === "last" ? "bg-acento" : "bg-texto-2"
                }`}
              />
              {i < items.length - 2 && <span className="w-0.5 flex-auto bg-divisor" />}
            </span>
            <span className="flex min-w-0 flex-auto flex-col gap-0.5 pb-3.5">
              <span className="flex justify-between gap-2.5">
                <span className="text-[15px] font-bold">
                  {it.kind === "next" && <span className="sr-only">Próximo hito: </span>}
                  {it.label}
                </span>
                <span className="whitespace-nowrap text-[13px] text-texto-2">{it.when}</span>
              </span>
              <TruncText text={it.text} className="text-[13px] text-texto-2" />
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}

export function MilestonesSkeleton() {
  return (
    <Loading label="tus hitos">
      <Bone className="h-[400px] min-w-0 flex-[1_1_380px] rounded-panel" />
    </Loading>
  );
}
