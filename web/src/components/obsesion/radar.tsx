// "En el radar": canciones que suben rápido sin llegar a obsesión, con su
// minigráfica de 7 días y su ratio (▲ con texto).
import { Artwork } from "@/components/artwork";
import { Bone, Loading } from "@/components/skeleton";
import { TruncText } from "@/components/trunc-text";
import { getObsessionRadar } from "@/lib/data";
import { fmtDec1, fmtInt } from "@/lib/format";

const PANEL = "flex min-w-0 flex-col gap-3.5 rounded-[18px] bg-superficie p-4 md:rounded-panel md:p-6";

export async function Radar({ today }: { today: string }) {
  const items = await getObsessionRadar(today);
  return (
    <section aria-labelledby="radar-h" className={`${PANEL} flex-[1_1_340px]`}>
      <div>
        <h2 id="radar-h" className="text-[17px] font-bold tracking-[-0.02em] md:text-[22px]">En el radar</h2>
        <p className="mt-1 text-[13px] text-texto-2 md:text-sm">Canciones que suben rápido. Puede que la siguiente obsesión esté aquí.</p>
      </div>
      {items.length === 0 ? (
        <p className="text-sm text-texto-2">Nada sube con fuerza esta semana.</p>
      ) : (
        <ol className="m-0 flex list-none flex-col p-0">
          {items.map((r) => {
            const max = Math.max(1, ...r.daily);
            const isNew = r.weekly_avg === 0;
            return (
              <li key={r.track_key} className="flex items-center gap-3 border-t border-divisor py-3">
                <Artwork src={r.cover_sm} alt={`Portada de ${r.album_name ?? r.name}`} name={r.name} width={52} height={52} className="size-[52px] flex-none rounded-miniatura" />
                <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <TruncText text={r.name} className="text-[15px] font-semibold" />
                  <TruncText text={`${r.artist_name} · ${fmtInt(r.plays_7d)} escuchas`} className="text-[13px] text-texto-2" />
                </span>
                <span className="flex flex-none flex-col items-end gap-1.5">
                  <span role="img" aria-label={`Escuchas de los últimos 7 días: ${r.daily.join(", ")}`} className="flex h-[22px] items-end gap-[3px]">
                    {r.daily.map((v, i) => (
                      <span
                        key={i}
                        className={`w-[5px] rounded-sm ${i === r.daily.length - 1 ? "bg-spark-on" : "bg-spark-off"}`}
                        style={{ height: Math.max(3, Math.round((v / max) * 22)) }}
                      />
                    ))}
                  </span>
                  <span className="text-xs font-bold">
                    {isNew ? "▲ nueva" : `▲ ${fmtDec1(r.ratio)}×`}
                    <span className="sr-only">{isNew ? " (sin escuchas antes)" : " frente a tu media semanal"}</span>
                  </span>
                </span>
              </li>
            );
          })}
        </ol>
      )}
      <p className="mt-auto text-xs leading-normal text-texto-2">▲ = escuchas de los últimos 7 días frente a tu media semanal con esa canción.</p>
    </section>
  );
}

export function RadarSkeleton() {
  return (
    <Loading label="el radar">
      <div className={`${PANEL} flex-[1_1_340px]`}>
        <Bone className="h-5 w-32" />
        {[0, 1, 2].map((i) => <Bone key={i} className="h-[52px] w-full" />)}
      </div>
    </Loading>
  );
}
