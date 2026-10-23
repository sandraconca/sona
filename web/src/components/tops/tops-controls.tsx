// Qué ranking ver: Artistas · Álbumes · Canciones (con cuántos distintos
// has escuchado en el periodo) y la vista Lista · Mosaico.
// Son enlaces que cambian la URL (e=…, v=…): funcionan sin JavaScript y se
// pueden guardar. Se conservan el periodo y el resto de opciones.
import Link from "next/link";

import { Bone, Loading } from "@/components/skeleton";
import { getKpis } from "@/lib/data";
import { fmtInt } from "@/lib/format";
import { ENTITIES, type TopsView } from "@/lib/tops";
import type { PeriodKey, TopEntity } from "@/lib/types";

const GROUP = "flex rounded-full bg-elevado p-[3px]";

function pill(active: boolean) {
  return `flex min-h-[38px] items-center justify-center gap-1.5 rounded-full px-4 text-[13px] no-underline md:px-[18px] md:text-sm ${
    active
      ? "bg-segmento-activo font-semibold text-texto shadow-[var(--segmento-sombra)]"
      : "font-medium text-texto-2 hover:text-texto"
  }`;
}

export async function TopsControls({ period, anchor, entity, view, hrefWith }: {
  period: PeriodKey;
  anchor: string;
  entity: TopEntity;
  view: TopsView;
  hrefWith: (changes: Record<string, string | null>) => string;
}) {
  const rows = await getKpis(period, anchor);
  const cur = rows.find((r) => r.periodo === "actual")!;
  const counts: Record<TopEntity, number> = { artist: cur.artists, album: cur.albums, track: cur.tracks };

  return (
    <section aria-label="Qué ranking ver" className="flex flex-wrap items-center justify-between gap-2.5">
      <div role="group" aria-label="Tipo de ranking" className={`${GROUP} w-full md:w-auto`}>
        {ENTITIES.map((e) => (
          <Link
            key={e.key}
            href={hrefWith({ e: e.slug, n: null })}
            aria-current={e.key === entity ? "true" : undefined}
            className={`${pill(e.key === entity)} flex-1 md:flex-none`}
          >
            {e.label}
            <span className={`text-xs ${e.key === entity ? "text-acento-texto" : "text-texto-2"}`}>
              {fmtInt(counts[e.key])}
              <span className="sr-only"> distintos en el periodo</span>
            </span>
          </Link>
        ))}
      </div>
      <div role="group" aria-label="Vista" className={GROUP}>
        {(["lista", "mosaico"] as const).map((v) => (
          <Link
            key={v}
            href={hrefWith({ v: v === "lista" ? null : v })}
            aria-current={v === view ? "true" : undefined}
            className={pill(v === view)}
          >
            {v === "lista" ? "Lista" : "Mosaico"}
          </Link>
        ))}
      </div>
    </section>
  );
}

export function TopsControlsSkeleton() {
  return (
    <Loading label="los tipos de ranking">
      <div className="flex flex-wrap justify-between gap-2.5">
        <Bone className="h-11 w-full rounded-full md:w-[380px]" />
        <Bone className="h-11 w-44 rounded-full" />
      </div>
    </Loading>
  );
}
