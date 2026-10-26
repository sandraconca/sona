// "Récords de bucle": cuatro tarjetas con tus marcas de todos los tiempos.
import { Artwork } from "@/components/artwork";
import { Bone, Loading } from "@/components/skeleton";
import { TruncText } from "@/components/trunc-text";
import { artistAlt } from "@/lib/images";
import { getLoopRecords } from "@/lib/data";
import { fmtInt } from "@/lib/format";
import { dayLong, monthYearLong } from "@/lib/period";
import type { LoopRecord } from "@/lib/types";

const CARD = "flex min-w-0 flex-col gap-3.5 rounded-[18px] bg-superficie p-4 md:rounded-panel md:p-5";

function describe(r: LoopRecord): { label: string; value: string; name: string; when: string; artist: boolean } {
  const song = `«${r.name}»${r.artist_name ? ` · ${r.artist_name}` : ""}`;
  const day = r.d_from ? dayLong(r.d_from).replace(/^[^,]+, /, "") : "";
  switch (r.record) {
    case "seguidas":
      return { label: "Más veces seguidas", value: fmtInt(r.value), name: song, when: day, artist: false };
    case "dia":
      return { label: "Más escuchas de una canción en un día", value: fmtInt(r.value), name: song, when: day, artist: false };
    case "semanas":
      return {
        label: "La obsesión más larga",
        value: `${fmtInt(r.value)} ${r.value === 1 ? "semana" : "semanas"}`,
        name: song,
        when: r.d_from && r.d_to ? `${monthYearLong(r.d_from)}${r.d_from.slice(0, 7) !== r.d_to.slice(0, 7) ? ` – ${monthYearLong(r.d_to)}` : ""}` : "",
        artist: false,
      };
    case "artista":
      return {
        label: "Artista con más obsesiones",
        value: fmtInt(r.value),
        name: r.name,
        when: r.d_from ? `canciones obsesión desde ${r.d_from.slice(0, 4)}` : "canciones obsesión",
        artist: true,
      };
  }
}

const ORDER: LoopRecord["record"][] = ["seguidas", "dia", "semanas", "artista"];

export async function LoopRecords() {
  const rows = await getLoopRecords();
  const sorted = ORDER.map((k) => rows.find((r) => r.record === k)).filter((r): r is LoopRecord => !!r);
  return (
    <section aria-labelledby="rec-h" className="flex flex-col gap-3 md:gap-4">
      <h2 id="rec-h" className="text-xl font-bold tracking-[-0.02em] md:text-[28px] md:tracking-[-0.025em]">Récords de bucle</h2>
      <div className="grid grid-cols-2 gap-2.5 md:grid-cols-[repeat(auto-fit,minmax(250px,1fr))] md:gap-4">
        {sorted.map((r) => {
          const d = describe(r);
          return (
            <div key={r.record} className={CARD}>
              <span className="text-[13px] font-medium text-texto-2">{d.label}</span>
              <span className="text-[28px] font-extrabold leading-none tracking-[-0.04em] md:text-[44px]">{d.value}</span>
              <div className="flex items-center gap-3 border-t border-divisor pt-3">
                <Artwork
                  src={r.image_sm}
                  alt={d.artist ? artistAlt(r.name, r.image_sm) : `Portada de ${r.album_name ?? r.name}`}
                  name={r.name}
                  width={44}
                  height={44}
                  className={`size-11 flex-none ${d.artist ? "rounded-full" : "rounded-miniatura"}`}
                />
                <span className="flex min-w-0 flex-col gap-0.5">
                  <TruncText text={d.name} className="text-sm font-semibold" />
                  <span className="text-xs text-texto-2">{d.when}</span>
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}

export function LoopRecordsSkeleton() {
  return (
    <Loading label="los récords">
      <div className="grid grid-cols-2 gap-2.5 md:grid-cols-4 md:gap-4">
        {[0, 1, 2, 3].map((i) => <Bone key={i} className="h-[150px] rounded-panel" />)}
      </div>
    </Loading>
  );
}
