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
//     artistas (formato antiguo, ~5 %): 64 ab67726900008f74 · 200 …bac3 · 640 …dd22 · 1000 …c46c
//   Las URL con otro formato (ids antiguos sin prefijo) se dejan como vienen:
//   por eso los componentes pasan siempre la URL MÁS GRANDE que tengan.
// * Last.fm: el tamaño va en la ruta (/i/u/64s/, /i/u/300x300/…). Solo sirve
//   300x300 y 770x0 (770 de ancho); se pide en .jpg, que pesa ~7 veces menos
//   que el .png con el mismo aspecto.

// Cada familia: todos sus prefijos y cuál usar hasta 150 px (md) y por encima (lg)
const SPOTIFY = [
  { all: ["ab67616d00004851", "ab67616d00001e02", "ab67616d0000b273"], md: "ab67616d00001e02", lg: "ab67616d0000b273" },
  { all: ["ab6761610000f178", "ab67616100005174", "ab6761610000e5eb"], md: "ab67616100005174", lg: "ab6761610000e5eb" },
  // aquí no hay ~300: la de 200 no llega al doble, se usa la de 640
  { all: ["ab67726900008f74", "ab6772690000bac3", "ab6772690000dd22", "ab6772690000c46c"], md: "ab6772690000dd22", lg: "ab6772690000dd22" },
];
const LASTFM = /^(https:\/\/lastfm[^/]*\/i\/u\/)(?:[^/]+\/)?([0-9a-f]{32})\.\w+$/;

/** URL de la variante adecuada para una imagen que se pinta a `cssPx` px como máximo. */
export function sizedImage(url: string | null | undefined, cssPx: number): string | null {
  if (!url) return null;
  const big = cssPx > 150;

  const m = url.match(/^(https:\/\/i\.scdn\.co\/image\/)([0-9a-f]{16})([0-9a-f]+)$/);
  if (m) {
    const fam = SPOTIFY.find((f) => f.all.includes(m[2]));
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

/** ¿Es una foto de artista de Spotify? Solo esos prefijos lo garantizan: un
 *  artista sin foto trae la portada de su álbum más escuchado (Spotify o
 *  Last.fm), y los ids antiguos sin prefijo no se pueden saber (se tratan como
 *  imagen, por prudencia). */
export function isArtistPhoto(url: string | null | undefined): boolean {
  return !!url && /^https:\/\/i\.scdn\.co\/image\/(ab6761610000|ab6772690000)/.test(url);
}

/** Texto alternativo de la imagen de un artista: «Foto de X» solo si lo es. */
export function artistAlt(name: string, url: string | null | undefined): string {
  return `${isArtistPhoto(url) ? "Foto" : "Imagen"} de ${name}`;
}
