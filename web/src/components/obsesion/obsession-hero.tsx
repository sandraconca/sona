// Panel protagonista de la Obsesión: la canción, el artista o el álbum del
// momento sobre su propia portada desenfocada (como en el Resumen), con su
// estado (▲ = ▼ con texto), una frase y cuatro cifras.
import { Artwork } from "@/components/artwork";
import { HeroBackdrop } from "@/components/hero-backdrop";
import { Loading } from "@/components/skeleton";
import { TruncText } from "@/components/trunc-text";
import { artistAlt } from "@/lib/images";
import { getObsessionDetail } from "@/lib/data";
import { fmtDec1, fmtInt } from "@/lib/format";
import { obsessionLine, trendLabel } from "@/lib/obsession";
import type { ObsessionDetail, ObsessionEntity } from "@/lib/types";

const PANEL = "relative overflow-hidden rounded-[18px] bg-superficie md:rounded-[24px]";

const NONE: Record<ObsessionEntity, string> = {
  track: "Ninguna canción en bucle",
  artist: "Ningún artista en bucle",
  album: "Ningún álbum en bucle",
};
const MIN: Record<ObsessionEntity, number> = { track: 5, album: 8, artist: 10 };

function subtitle(o: ObsessionDetail) {
  if (o.entity === "track") return [o.artist_name, o.album_name !== o.name ? o.album_name : null].filter(Boolean).join(" · ");
  if (o.entity === "artist") {
    const macro = o.macro && o.macro !== "Sin género" ? o.macro : null;
    const n = o.extra.tracks_7d;
    return [macro, n ? `${n} ${n === 1 ? "canción distinta" : "canciones distintas"} esta semana` : null].filter(Boolean).join(" · ");
  }
  return [o.artist_name, o.extra.total_tracks ? `${o.extra.total_tracks} canciones` : null].filter(Boolean).join(" · ");
}

function stats(o: ObsessionDetail): { v: string; l: string }[] {
  const s = [
    { v: fmtInt(o.plays_7d), l: "escuchas en 7 días" },
    // Sin escuchas en los 90 días anteriores, el ratio no dice nada: "nueva"
    o.weekly_avg > 0 ? { v: `${fmtDec1(o.ratio)}×`, l: "tu media semanal" } : { v: "Nueva", l: "sin escuchas en 90 días" },
    { v: `${fmtInt(o.share_pct)} %`, l: "de todo lo que escuchaste" },
  ];
  if (o.entity === "track" && o.extra.max_streak && o.extra.max_streak >= 2) {
    s.push({ v: fmtInt(o.extra.max_streak), l: "veces seguidas, su récord" });
  }
  if (o.entity === "artist" && o.extra.days_in_a_row && o.extra.days_in_a_row >= 2) {
    s.push({ v: fmtInt(o.extra.days_in_a_row), l: "días seguidos" });
  }
  if (o.entity === "album" && o.extra.tracks_heard) {
    s.push({
      v: o.extra.total_tracks ? `${o.extra.tracks_heard} de ${o.extra.total_tracks}` : fmtInt(o.extra.tracks_heard),
      l: "canciones escuchadas",
    });
  }
  return s;
}

function Stats({ o }: { o: ObsessionDetail }) {
  const list = stats(o);
  return (
    // En móvil, 3 cifras en una fila; 4, en dos filas de dos
    <div className={`grid gap-x-4 gap-y-4 md:mt-1 md:flex md:flex-wrap md:gap-9 ${list.length === 3 ? "grid-cols-3" : "grid-cols-2"}`}>
      {list.map((s) => (
        <div key={s.l}>
          <div className="text-[28px] font-extrabold leading-none tracking-[-0.035em] md:text-[40px]">{s.v}</div>
          <div className="mt-1 text-xs text-heroe-texto-2 md:mt-1.5 md:text-[13px]">{s.l}</div>
        </div>
      ))}
    </div>
  );
}

export async function ObsessionHero({ kind, today }: { kind: ObsessionEntity; today: string }) {
  const o = await getObsessionDetail(kind, today);

  if (!o) {
    return (
      <article aria-labelledby="obs-h" className={`${PANEL} flex flex-col gap-3 p-5 md:p-9`}>
        <h2 id="obs-h" className="text-2xl font-extrabold tracking-[-0.03em] md:text-[32px]">{NONE[kind]}</h2>
        <p className="text-sm text-texto-2 md:text-[15px]">
          Nada ha sumado {MIN[kind]} escuchas o más en estos 7 días con el doble de su media habitual.
        </p>
      </article>
    );
  }

  const round = kind === "artist";
  const alt = round ? artistAlt(o.name, o.image) : `Portada de ${o.entity === "album" ? o.name : o.album_name ?? o.name}`;
  const line = obsessionLine(o);

  return (
    <article aria-labelledby="obs-h" className={PANEL}>
      <HeroBackdrop src={o.image_md ?? o.image} />
      <div className="relative flex flex-wrap items-center gap-4 p-4 text-heroe-texto md:gap-9 md:p-9">
        <Artwork
          src={o.image}
          alt={alt}
          name={o.name}
          width={260}
          height={260}
          eager
          className={`size-[92px] flex-none shadow-[0_24px_60px_rgba(0,0,0,0.4)] md:size-[260px] ${round ? "rounded-full" : "rounded-destacada"}`}
        />
        <div className="flex min-w-0 flex-[1_1_150px] flex-col gap-2 md:flex-[1_1_340px] md:gap-4">
          <span className="self-start rounded-full bg-heroe-chip px-3 py-1.5 text-xs font-bold text-heroe-texto md:text-[13px]">
            {trendLabel(o)}
          </span>
          <div>
            <TruncText
              as="h2"
              id="obs-h"
              text={o.name}
              lines={2}
              className="text-2xl font-extrabold leading-[1.05] tracking-[-0.03em] md:text-[56px] md:leading-none md:tracking-[-0.04em]"
            />
            {subtitle(o) && (
              <TruncText as="p" text={subtitle(o)} className="mt-1 text-sm font-medium text-heroe-texto-2 md:mt-2.5 md:text-xl" />
            )}
          </div>
          {line && <p className="max-w-[520px] text-[13px] leading-normal text-heroe-texto-2 md:text-[15px]">{line}</p>}
          {/* Cifras: en escritorio, dentro de esta columna (en móvil, debajo, en 2 columnas) */}
          <div className="max-md:hidden"><Stats o={o} /></div>
        </div>
        <div className="w-full md:hidden"><Stats o={o} /></div>
      </div>
    </article>
  );
}

export function ObsessionHeroSkeleton() {
  return (
    <Loading label="la obsesión del momento">
      <div className={`${PANEL} flex items-center gap-4 p-4 md:min-h-[330px] md:gap-9 md:p-9`}>
        <div className="size-[92px] flex-none rounded-destacada bg-elevado md:size-[260px]" />
        <div className="flex flex-1 flex-col gap-3">
          <div className="h-6 w-40 rounded-full bg-elevado" />
          <div className="h-10 w-72 rounded bg-elevado" />
          <div className="h-4 w-56 rounded bg-elevado" />
        </div>
      </div>
    </Loading>
  );
}
