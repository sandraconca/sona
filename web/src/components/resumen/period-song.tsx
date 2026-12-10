// «Canción del mes» / «Canción del año» (decisión del 10/12/2026).
//
// Con Mes o Año, el Resumen muestra aquí la nº 1 de Tops → Canciones del
// periodo, en lugar de la Obsesión de la semana (que solo miraría su última
// semana). Mismo panel que la obsesión: portada desenfocada de fondo, título,
// «Artista · Álbum», dos cifras grandes y una minigráfica (escuchas por mes en
// Año; por semana en Mes).
import { HeroBackdrop } from "@/components/hero-backdrop";
import { TruncText } from "@/components/trunc-text";
import { getPeriodSong } from "@/lib/data";
import { fmtDec1, fmtInt } from "@/lib/format";
import { sizedImage } from "@/lib/images";
import { bestBucket, periodSongBar, periodSongEyebrow, periodSongSentence } from "@/lib/period-song";

const PANEL = "relative overflow-hidden rounded-[18px] bg-superficie md:rounded-panel";

export async function PeriodSongPanel({ period, anchor }: { period: "month" | "year"; anchor: string }) {
  const s = await getPeriodSong(period, anchor);
  const unit = period === "year" ? "año" : "mes";

  if (!s) {
    return (
      <article aria-labelledby="song-h" className={`${PANEL} flex flex-col gap-3 p-5 md:p-8`}>
        <span className="text-[11px] font-semibold uppercase tracking-[0.04em] text-texto-2 md:text-[13px]">
          Canción del {unit}
        </span>
        <h2 id="song-h" className="text-2xl font-extrabold leading-tight tracking-[-0.03em] md:text-[28px]">
          Sin escuchas
        </h2>
        <p className="text-sm text-texto-2 md:text-[15px]">No hay ninguna escucha en este {unit}.</p>
      </article>
    );
  }

  const max = Math.max(1, ...s.buckets.map((b) => b.escuchas));
  const best = bestBucket(s);
  const cover = s.cover_url ?? s.cover_md;
  // «Artista · Álbum» (se omite el álbum si se llama como la canción)
  const byline = s.album_name && s.album_name !== s.name ? `${s.artist_name} · ${s.album_name}` : s.artist_name;
  const share = s.share === null ? null : `${fmtDec1(s.share)} %`;
  const bars = s.buckets.map((b) => ({ ...b, label: periodSongBar(period, b) }));

  return (
    <article aria-labelledby="song-h" className={PANEL}>
      <HeroBackdrop src={s.cover_md ?? s.cover_url} />

      <div className="relative flex flex-wrap items-center gap-3.5 p-3.5 text-heroe-texto md:gap-8 md:p-8">
        {cover && (
          <img
            src={sizedImage(cover, 220)!}
            alt={`Portada de ${s.name}`}
            width={220}
            height={220}
            className="size-[92px] flex-none rounded-[10px] object-cover shadow-[0_10px_24px_rgba(0,0,0,0.35)] md:size-[220px] md:rounded-xl md:shadow-[0_20px_50px_rgba(0,0,0,0.35)]"
          />
        )}

        <div className="flex min-w-0 flex-[1_1_180px] flex-col gap-1 md:flex-[1_1_280px] md:gap-3.5">
          <span className="text-[11px] font-semibold uppercase tracking-[0.04em] text-heroe-texto-2 md:text-[13px]">
            {periodSongEyebrow(s)}
          </span>
          <div>
            <TruncText
              as="h2"
              id="song-h"
              text={s.name}
              lines={2}
              className="text-xl font-extrabold leading-[1.1] tracking-[-0.03em] md:text-[44px] md:leading-[1.02] md:tracking-[-0.035em]"
            />
            <TruncText
              as="p"
              text={byline}
              className="mt-0.5 text-[13px] text-heroe-texto-2 md:mt-1.5 md:text-[19px] md:font-medium"
            />
          </div>
          {/* Móvil: las cifras en una línea */}
          <p className="text-[13px] md:hidden">
            <span className="font-bold">{fmtInt(s.plays)}</span> escuchas
            {share && <> · <span className="font-bold">{share}</span> de las tuyas</>}
          </p>
          <p className="text-xs text-heroe-texto-2 md:text-sm">{periodSongSentence(s)}</p>
        </div>

        {/* Escritorio: cifras grandes y minigráfica */}
        <div className="hidden min-w-[240px] flex-[0_1_300px] flex-col gap-4 md:flex">
          <div className="flex gap-7">
            <div>
              <div className="text-[40px] font-extrabold leading-none tracking-[-0.035em]">{fmtInt(s.plays)}</div>
              <div className="mt-1 text-[13px] text-heroe-texto-2">escuchas</div>
            </div>
            {share && (
              <div>
                <div className="text-[40px] font-extrabold leading-none tracking-[-0.035em]">{share}</div>
                <div className="mt-1 text-[13px] text-heroe-texto-2">de tus escuchas</div>
              </div>
            )}
          </div>
          <div
            role="img"
            aria-label={`Escuchas de la canción por ${period === "year" ? "mes" : "semana"}: ${bars
              .map((b) => b.label.long)
              .join("; ")}`}
            className="flex h-16 items-end gap-1.5"
          >
            {bars.map((b) => (
              <div key={b.desde} title={b.label.long} className="flex min-w-0 flex-1 flex-col items-center gap-[5px]">
                <div
                  className={`w-full rounded ${b.desde === best.desde && b.escuchas > 0 ? "bg-spark-on" : "bg-spark-off"}`}
                  style={{ height: Math.round((b.escuchas / max) * 44) + 4 }}
                />
                <span aria-hidden="true" className="whitespace-nowrap text-[11px] text-heroe-texto-2">{b.label.short}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </article>
  );
}
