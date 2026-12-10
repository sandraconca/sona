// Textos de la «Canción del mes / del año» (funciones puras, probadas en
// period-song.test.ts). El panel está en components/resumen/period-song.tsx.
import { fmtInt } from "@/lib/format";
import { bucketLabel, monthName } from "@/lib/period";
import type { PeriodSong } from "@/lib/types";

const day = (iso: string) => Number(iso.slice(8, 10));
const plural = (n: number, one: string, many: string) => `${fmtInt(n)} ${n === 1 ? one : many}`;

/** Título pequeño del panel: «Canción del año · hasta hoy». */
export function periodSongEyebrow(s: Pick<PeriodSong, "period" | "is_current">): string {
  return `Canción del ${s.period === "year" ? "año" : "mes"}${s.is_current ? " · hasta hoy" : ""}`;
}

/** Etiqueta de cada barra: inicial del mes (Año) o días de la semana (Mes). */
export function periodSongBar(period: PeriodSong["period"], b: PeriodSong["buckets"][number]) {
  if (period === "year") {
    const { short, long } = bucketLabel("year", b.desde);
    return { short, long: `${long}: ${plural(b.escuchas, "escucha", "escuchas")}` };
  }
  const range = b.desde === b.hasta ? `${day(b.desde)}` : `${day(b.desde)}–${day(b.hasta)}`;
  return {
    short: range,
    long: `Del ${day(b.desde)} al ${day(b.hasta)} de ${monthName(b.desde)}: ${plural(b.escuchas, "escucha", "escuchas")}`,
  };
}

/** La barra con más escuchas (la primera, si empatan). */
export function bestBucket(s: Pick<PeriodSong, "buckets">) {
  return s.buckets.reduce((a, b) => (b.escuchas > a.escuchas ? b : a), s.buckets[0]);
}

/** Frase de abajo: en cuántos meses (o días) sonó y su mejor mes (o semana). */
export function periodSongSentence(s: Pick<PeriodSong, "period" | "buckets" | "days" | "days_total">): string {
  const best = bestBucket(s);
  if (s.period === "year") {
    const months = s.buckets.filter((b) => b.escuchas > 0).length;
    const top = `Su mejor mes fue ${monthName(best.desde)}, con ${plural(best.escuchas, "escucha", "escuchas")}.`;
    // En enero (un solo mes hasta hoy) «sonó en 1 de 1 meses» no aporta nada
    return s.buckets.length === 1 ? top : `Sonó en ${months} de los ${s.buckets.length} meses. ${top}`;
  }
  const spread = `La escuchaste ${plural(s.days, "día", "días")} de ${s.days_total}.`;
  if (s.buckets.length === 1) return spread;
  const week = best.desde === best.hasta ? `el día ${day(best.desde)}` : `del ${day(best.desde)} al ${day(best.hasta)}`;
  return `${spread} Su mejor semana fue ${week}, con ${plural(best.escuchas, "escucha", "escuchas")}.`;
}
