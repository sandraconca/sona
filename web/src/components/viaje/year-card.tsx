// "Vuelve a un año": un selector de años y la ficha del año elegido sobre la
// portada desenfocada de su álbum nº 1: frase, tres cifras, sus nº 1 (artista,
// canción y álbum), sus géneros y cuántos de sus artistas top siguen sonando.
import Link from "next/link";

import { Artwork } from "@/components/artwork";
import { HeroBackdrop } from "@/components/hero-backdrop";
import { Bone, Loading } from "@/components/skeleton";
import { StackedBar } from "@/components/stacked-bar";
import { TruncText } from "@/components/trunc-text";
import { getYearsOverview } from "@/lib/data";
import { fmtInt } from "@/lib/format";
import { GROUPS } from "@/lib/genres";
import { agoText, oneIn, survivorsText, yearLine } from "@/lib/viaje";

const PANEL = "relative overflow-hidden rounded-[18px] bg-superficie md:rounded-[24px]";

export async function YearSection({ year, today, hrefWith }: {
  year: number;
  today: string;
  hrefWith: (changes: Record<string, string | null>) => string;
}) {
  const all = await getYearsOverview(today);
  const y = all.find((x) => x.year === year);
  if (!y) return null;
  const current = Number(today.slice(0, 4));
  const isCurrent = year === current;

  const total = Object.values(y.mix).reduce((a, b) => a + (b ?? 0), 0) || 1;
  const segments = GROUPS.map((g) => ({ key: g.key, pct: (100 * (y.mix[g.key] ?? 0)) / total }));
  const ones = [
    {
      label: "Artista nº 1", name: y.top_artist.name, round: true,
      sub: `1 de cada ${oneIn(y.top_artist.plays, y.plays)} escuchas`,
      img: y.top_artist.image, alt: `${y.top_artist.has_photo ? "Foto" : "Imagen"} de ${y.top_artist.name}`,
    },
    {
      label: "Canción nº 1", name: y.top_track.name, round: false,
      sub: `${y.top_track.artist_name} · ${fmtInt(y.top_track.plays)} escuchas`,
      img: y.top_track.cover, alt: `Portada de ${y.top_track.album_name ?? y.top_track.name}`,
    },
    ...(y.top_album ? [{
      label: "Álbum nº 1", name: y.top_album.name, round: false,
      sub: `${y.top_album.artist_name} · ${fmtInt(y.top_album.plays)} escuchas`,
      img: y.top_album.cover, alt: `Portada de ${y.top_album.name}`,
    }] : []),
  ];
  const stats = [
    { v: fmtInt(y.plays), l: "escuchas" },
    { v: fmtInt(y.artists), l: "artistas" },
    { v: y.discoveries === null ? "—" : fmtInt(y.discoveries), l: y.discoveries === null ? "descubrimientos (desde 2018)" : "descubrimientos" },
  ];
  const topsHref = isCurrent ? "/tops?p=ano" : `/tops?p=ano&d=${year}-12-31`;

  return (
    <section aria-labelledby="ano-h" className="flex flex-col gap-3 md:gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h2 id="ano-h" className="text-xl font-bold tracking-[-0.02em] md:text-[28px] md:tracking-[-0.025em]">Vuelve a un año</h2>
        {/* Años: en móvil, una fila que se desliza */}
        <div className="sin-scrollbar -mx-4 w-[calc(100%+2rem)] overflow-x-auto px-4 md:mx-0 md:w-auto md:px-0">
          <div role="group" aria-label="Elegir año" className="flex w-max gap-1.5 md:w-auto md:flex-wrap">
            {all.map((x) => {
              const on = x.year === year;
              return (
                <Link
                  key={x.year}
                  href={hrefWith({ ano: x.year === current - 1 ? null : String(x.year), edad: null })}
                  scroll={false}
                  aria-current={on ? "true" : undefined}
                  className={`flex min-h-11 min-w-16 items-center justify-center rounded-full px-3.5 text-sm no-underline ${
                    on ? "bg-texto font-bold text-fondo" : "bg-elevado font-medium text-texto hover:bg-divisor"
                  }`}
                >
                  {x.year}
                </Link>
              );
            })}
          </div>
        </div>
      </div>

      <article aria-labelledby="yr-h" className={PANEL}>
        <HeroBackdrop src={y.top_album?.cover ?? y.top_track.cover} />
        <div className="relative flex flex-col gap-5 p-4 text-heroe-texto md:gap-[26px] md:p-8">
          <div className="flex flex-wrap items-end justify-between gap-5">
            <div className="min-w-0 flex-[1_1_320px]">
              <span className="text-xs font-semibold uppercase tracking-[0.04em] text-heroe-texto-2 md:text-[13px]">
                {isCurrent ? "Hasta hoy" : agoText(year, current).replace(/^h/, "H")}
              </span>
              <h3 id="yr-h" className="mt-1 text-[44px] font-extrabold leading-none tracking-[-0.045em] md:text-[64px]">Tu {year}</h3>
              <p className="mt-2.5 max-w-[560px] text-[15px] leading-[1.45] text-heroe-texto-2 md:text-base">
                {yearLine(year, all, today)}
              </p>
            </div>
            <div className="grid w-full grid-cols-3 gap-4 md:flex md:w-auto md:gap-8">
              {stats.map((s) => (
                <div key={s.l}>
                  <div className="text-2xl font-extrabold leading-none tracking-[-0.035em] md:text-[34px]">{s.v}</div>
                  <div className="mt-1.5 text-xs text-heroe-texto-2 md:text-[13px]">{s.l}</div>
                </div>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-2.5 md:grid-cols-[repeat(auto-fit,minmax(240px,1fr))] md:gap-3.5">
            {ones.map((o) => (
              <div key={o.label} className="flex min-w-0 items-center gap-3.5 rounded-kpi bg-heroe-chip p-3 md:p-3.5">
                <Artwork
                  src={o.img}
                  alt={o.alt}
                  name={o.name}
                  width={72}
                  height={72}
                  className={`size-14 flex-none md:size-[72px] ${o.round ? "rounded-full" : "rounded-miniatura"}`}
                />
                <span className="flex min-w-0 flex-col gap-0.5">
                  <span className="text-[11px] font-semibold uppercase tracking-[0.04em] text-heroe-texto-2 md:text-xs">{o.label}</span>
                  <TruncText text={o.name} className="text-base font-bold md:text-[17px]" />
                  <TruncText text={o.sub} className="text-[13px] text-heroe-texto-2" />
                </span>
              </div>
            ))}
          </div>

          <div className="flex flex-col gap-2.5">
            <span className="text-[13px] font-semibold text-heroe-texto-2">Sus géneros</span>
            <StackedBar segments={segments} label={`Géneros de ${year}`} height={26} minLabel={9} />
            <ul className="m-0 flex list-none flex-wrap gap-x-4 gap-y-1.5 p-0" aria-hidden="true">
              {GROUPS.map((g) => {
                const pct = segments.find((s) => s.key === g.key)!.pct;
                if (pct < 0.5) return null;
                return (
                  <li key={g.key} className="flex items-center gap-[7px] text-xs text-heroe-texto-2">
                    <span className="size-2.5 rounded-[3px]" style={{ background: g.color }} />
                    {g.short} {Math.round(pct)} %
                  </li>
                );
              })}
            </ul>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-heroe-divisor pt-4 md:pt-[18px]">
            <span className="text-sm md:text-[15px]">{survivorsText(y, current)}</span>
            <Link
              href={topsHref}
              className="flex min-h-11 items-center gap-1.5 rounded-full bg-boton px-[18px] text-sm font-semibold text-white no-underline"
            >
              Ver los tops de {year}
              <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M6 3.5 L10.5 8 L6 12.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>
            </Link>
          </div>
        </div>
      </article>
    </section>
  );
}

export function YearSectionSkeleton() {
  return (
    <Loading label="la ficha del año">
      <div className="flex flex-col gap-4">
        <Bone className="h-8 w-56" />
        <Bone className="h-[520px] rounded-[24px]" />
      </div>
    </Loading>
  );
}
