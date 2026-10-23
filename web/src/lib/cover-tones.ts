// Tonos de una portada para el "color ambiental" de la cabecera.
//
// Se calculan EN EL SERVIDOR: se descarga la versión pequeña de la portada,
// sharp la reduce a 3 × 3 píxeles (cada uno es la media de una zona) y se
// eligen dos: el más saturado y el que más se aleja de él en tono.
// El resultado se guarda en caché ("use cache", compartida): la misma URL
// siempre da los mismos colores, así que solo se calcula una vez por portada.
import "server-only";

import { cacheLife } from "next/cache";
import sharp from "sharp";

export type Rgb = [number, number, number];

/** Matiz (0–360) y saturación (0–1) de un color, en el modelo HSL. */
function hueSat([r, g, b]: Rgb): { h: number; s: number } {
  const [R, G, B] = [r / 255, g / 255, b / 255];
  const max = Math.max(R, G, B);
  const min = Math.min(R, G, B);
  const l = (max + min) / 2;
  const d = max - min;
  if (d === 0) return { h: 0, s: 0 };
  const s = d / (1 - Math.abs(2 * l - 1));
  let h = max === R ? ((G - B) / d) % 6 : max === G ? (B - R) / d + 2 : (R - G) / d + 4;
  h *= 60;
  return { h: h < 0 ? h + 360 : h, s };
}

/** Elige dos tonos de una lista de píxeles (exportada para los tests). */
export function pickTones(pixels: Rgb[]): [Rgb, Rgb] {
  const scored = pixels.map((p) => ({ p, ...hueSat(p) }));
  const main = scored.reduce((a, b) => (b.s > a.s ? b : a));
  const hueDist = (a: number, b: number) => Math.min(Math.abs(a - b), 360 - Math.abs(a - b));
  // El segundo: lejos en matiz, pero que tenga algo de color (si no, cuenta poco)
  const second = scored
    .filter((x) => x !== main)
    .reduce((a, b) => (hueDist(b.h, main.h) * (0.3 + b.s) > hueDist(a.h, main.h) * (0.3 + a.s) ? b : a));
  return [main.p, second.p];
}

export async function coverTones(url: string): Promise<[Rgb, Rgb] | null> {
  "use cache";
  cacheLife("max");
  try {
    const res = await fetch(url);
    if (!res.ok) return null;
    const { data } = await sharp(Buffer.from(await res.arrayBuffer()))
      .resize(3, 3, { fit: "fill" })
      .removeAlpha()
      .raw()
      .toBuffer({ resolveWithObject: true });
    const pixels: Rgb[] = [];
    for (let i = 0; i + 2 < data.length; i += 3) pixels.push([data[i], data[i + 1], data[i + 2]]);
    return pickTones(pixels);
  } catch (e) {
    // Sin tonos no pasa nada: la cabecera queda sin degradado
    console.error("[sona] coverTones:", (e as Error).message);
    return null;
  }
}
