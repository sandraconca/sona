// Color ambiental del Resumen: los tonos de la portada de la obsesión del momento.
import { Ambient } from "@/components/ambient";
import { getObsession } from "@/lib/data";

export async function ResumenAmbient({ anchor }: { anchor: string }) {
  // Misma consulta que el panel de Obsesión: la caché la reutiliza
  const o = await getObsession(anchor);
  return <Ambient src={o?.cover_md ?? o?.cover_url} />;
}
