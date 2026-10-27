// Armazón común para listas por periodo: la mensual lo usa hoy y una futura
// anual podrá aportar su selector de año y sus 50 canciones sin otro diseño.
import { Artwork } from "@/components/artwork";

type Cover = { name: string; cover: string | null };

export function PlaylistMosaic({ tracks, small = false }: { tracks: Cover[]; small?: boolean }) {
  return (
    <div role="img" aria-label={`Portadas de las primeras canciones: ${tracks.slice(0, 4).map((t) => t.name).join(", ")}`}
      className={`grid flex-none grid-cols-2 grid-rows-2 gap-0.5 overflow-hidden rounded-[10px] ${small ? "size-[72px]" : "size-[88px] md:size-[120px]"}`}>
      {[0, 1, 2, 3].map((i) => tracks[i]
        ? <Artwork key={i} src={tracks[i].cover} alt="" name={tracks[i].name} width={small ? 36 : 60} height={small ? 36 : 60} className="size-full" eager />
        : <span key={i} aria-hidden="true" className="bg-elevado" />)}
    </div>
  );
}

export function PlaylistCard({ labelledBy, header, children }: {
  labelledBy: string;
  header: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <article aria-labelledby={labelledBy} className="min-w-0 rounded-panel bg-superficie">
      <div className="flex flex-wrap items-center gap-4 p-4 md:gap-5 md:px-6 md:py-5">{header}</div>
      {children}
    </article>
  );
}
