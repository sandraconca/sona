// Elegir el tamaño de imagen justo para pantallas retina: la variante debe
// medir al menos el DOBLE que la imagen en CSS (decisión del 26/10).
//   · hasta 150 px en CSS → variante de ~300 px
//   · más de 150 px       → variante de ~640 px
//
// Da igual qué tamaño haya devuelto la base de datos: la URL se reescribe.
// * Spotify (i.scdn.co): cada tamaño es un prefijo distinto del mismo id
//   (el mismo patrón que verifica la ingesta en derive-image-sizes).
//     portadas: 64 ab67616d00004851 · 300 ab67616d00001e02 · 640 ab67616d0000b273
//     artistas: 160 ab6761610000f178 · 320 ab67616100005174 · 640 ab6761610000e5eb
// * Last.fm: el tamaño va en la ruta (/i/u/64s/, /i/u/300x300/…). Solo sirve
//   300x300 y 770x0 (770 de ancho); se pide en .jpg, que pesa ~7 veces menos
//   que el .png con el mismo aspecto.

const SPOTIFY = [
  { small: "ab67616d00004851", md: "ab67616d00001e02", lg: "ab67616d0000b273" },   // portadas
  { small: "ab6761610000f178", md: "ab67616100005174", lg: "ab6761610000e5eb" },   // artistas
];
const LASTFM = /^(https:\/\/lastfm[^/]*\/i\/u\/)(?:[^/]+\/)?([0-9a-f]{32})\.\w+$/;

/** URL de la variante adecuada para una imagen que se pinta a `cssPx` px como máximo. */
export function sizedImage(url: string | null | undefined, cssPx: number): string | null {
  if (!url) return null;
  const big = cssPx > 150;

  const m = url.match(/^(https:\/\/i\.scdn\.co\/image\/)([0-9a-f]{16})([0-9a-f]+)$/);
  if (m) {
    const fam = SPOTIFY.find((f) => [f.small, f.md, f.lg].includes(m[2]));
    return fam ? `${m[1]}${big ? fam.lg : fam.md}${m[3]}` : url;
  }

  const l = url.match(LASTFM);
  if (l) return `${l[1]}${big ? "770x0" : "300x300"}/${l[2]}.jpg`;

  return url;
}

type Sized = { image_url?: string | null; image_md?: string | null; image_sm?: string | null };

/** La primera URL que exista (el tamaño lo ajusta después sizedImage). */
export function anyImage(x: Sized): string | null {
  return x.image_url ?? x.image_md ?? x.image_sm ?? null;
}
