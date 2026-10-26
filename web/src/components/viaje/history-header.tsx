// Cabecera de Viaje en el tiempo: desde cuándo tienes datos y tres cifras de
// todo tu historial (escuchas, artistas y tu racha más larga de días seguidos).
import { Bone, Loading } from "@/components/skeleton";
import { getHistoryTotals } from "@/lib/data";
import { fmtInt } from "@/lib/format";
import { longDate, sinceText } from "@/lib/viaje";

function Figure({ v, l, title }: { v: string; l: string; title?: string }) {
  return (
    <div title={title}>
      <div className="text-2xl font-extrabold leading-none tracking-[-0.03em] md:text-[30px]">{v}</div>
      <div className="mt-1 text-xs text-texto-2 md:text-[13px]">{l}</div>
    </div>
  );
}

export async function HistoryHeader({ today }: { today: string }) {
  const t = await getHistoryTotals();
  const first = t.first_played.slice(0, 10);
  return (
    <section aria-label="Tu historial" className="flex flex-wrap items-end justify-between gap-5">
      <div>
        <p className="mb-1 text-[13px] font-medium text-texto-2 md:mb-1.5 md:text-sm">
          Desde el {longDate(first)} · {sinceText(first, today)}
        </p>
        <h1 className="text-[30px] font-bold leading-[1.1] tracking-[-0.025em] md:text-4xl">Viaje en el tiempo</h1>
      </div>
      <div className="flex flex-wrap gap-6 md:gap-8">
        <Figure v={fmtInt(t.plays)} l="escuchas" />
        <Figure v={fmtInt(t.artists)} l="artistas" />
        <Figure
          v={`${fmtInt(t.best_streak)} días`}
          l="de música seguida, tu récord"
          title={t.best_from && t.best_to ? `Del ${longDate(t.best_from)} al ${longDate(t.best_to)}` : undefined}
        />
      </div>
    </section>
  );
}

export function HistoryHeaderSkeleton() {
  return (
    <Loading label="tu historial">
      <div className="flex flex-wrap items-end justify-between gap-5">
        <div className="flex flex-col gap-2">
          <Bone className="h-3 w-56" />
          <Bone className="h-9 w-72 md:h-10" />
        </div>
        <Bone className="h-12 w-80" />
      </div>
    </Loading>
  );
}
