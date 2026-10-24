// "Qué suena en cada momento": las cuatro franjas del día (madrugada 0–6,
// mañana 6–14, tarde 14–21, noche 21–24) con su % de escuchas y el artista
// que más suena en cada una.
import { Artwork } from "@/components/artwork";
import { Bone, Loading } from "@/components/skeleton";
import { TruncText } from "@/components/trunc-text";
import { WINDOW_DAYS, pad2, type DayFilter } from "@/lib/clock";
import { getFranjas } from "@/lib/data";
import { fmtInt } from "@/lib/format";
import { addDays } from "@/lib/period";

const CARD = "flex min-w-0 flex-col gap-3 rounded-kpi bg-superficie p-4 md:p-5";

export async function Franjas({ today, filter }: { today: string; filter: DayFilter }) {
  const rows = await getFranjas(addDays(today, -(WINDOW_DAYS - 1)), today, filter);

  return (
    <section aria-labelledby="franjas-h" className="flex flex-col gap-2.5 md:gap-[18px]">
      <h2 id="franjas-h" className="text-xl font-bold tracking-[-0.02em] md:text-[28px] md:tracking-[-0.025em]">
        Qué suena en cada momento
      </h2>
      <div className="grid grid-cols-2 gap-2.5 md:grid-cols-[repeat(auto-fit,minmax(240px,1fr))] md:gap-4">
        {rows.map((f) => (
          <div key={f.orden} className={CARD}>
            <div className="flex flex-col gap-0.5 md:flex-row md:items-baseline md:justify-between md:gap-2">
              <span className="text-xs font-semibold uppercase tracking-[0.06em] text-texto-2">{f.franja}</span>
              <span className="text-xs text-texto-2">{pad2(f.desde)} – {pad2(f.hasta)} h</span>
            </div>
            <span className="text-[34px] font-bold leading-none tracking-[-0.03em] md:text-[44px]">
              {fmtInt(Math.round(f.pct))} %
              <span className="sr-only"> de tus escuchas ({fmtInt(f.plays)})</span>
            </span>
            {f.artist_name ? (
              <div className="flex items-center gap-3">
                <Artwork
                  src={f.artist_image_sm ?? f.artist_image}
                  alt=""
                  name={f.artist_name}
                  width={48}
                  height={48}
                  className="size-11 flex-none rounded-full md:size-12"
                />
                <span className="flex min-w-0 flex-col">
                  <TruncText text={f.artist_name} className="text-[15px] font-semibold" />
                  {f.macro && f.macro !== "Sin género" && (
                    <TruncText text={f.macro} className="text-[13px] text-texto-2" />
                  )}
                </span>
              </div>
            ) : (
              <span className="text-[13px] text-texto-2">Sin escuchas en esta franja.</span>
            )}
          </div>
        ))}
      </div>
    </section>
  );
}

export function FranjasSkeleton() {
  return (
    <Loading label="las franjas del día">
      <div className="flex flex-col gap-[18px]">
        <Bone className="h-8 w-72" />
        <div className="grid grid-cols-2 gap-2.5 md:grid-cols-4 md:gap-4">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className={CARD}>
              <Bone className="h-3 w-24" />
              <Bone className="h-10 w-20" />
              <Bone className="h-11 w-full" />
            </div>
          ))}
        </div>
      </div>
    </Loading>
  );
}
