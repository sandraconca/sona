// Color ambiental del Resumen: los tonos de la portada del panel principal
// (la obsesión de la semana en Día y Semana; la canción del periodo en Mes y Año).
import { Ambient } from "@/components/ambient";
import { getObsession, getPeriodSong } from "@/lib/data";

export async function ResumenAmbient({
  anchor,
  songPeriod,
  periodAnchor,
}: {
  anchor: string;
  songPeriod: "month" | "year" | null;
  periodAnchor: string;
}) {
  // Mismas consultas que los paneles: la caché las reutiliza
  const o = songPeriod ? await getPeriodSong(songPeriod, periodAnchor) : await getObsession(anchor);
  return <Ambient src={o?.cover_md ?? o?.cover_url} />;
}
