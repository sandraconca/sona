// Elegir el tamaño de imagen justo (las funciones de la base devuelven tres:
// grande ≈ 640, mediana ≈ 300 y pequeña ≈ 64–160). Si falta un tamaño, se usa
// el siguiente que exista.

type Sized = { image_url?: string | null; image_md?: string | null; image_sm?: string | null };

/** Para miniaturas de 36–48 px. */
export function smallImage(x: Sized): string | null {
  return x.image_sm ?? x.image_md ?? x.image_url ?? null;
}

/** Para imágenes destacadas de 200 px o más (pantallas de alta densidad: la grande). */
export function largeImage(x: Sized): string | null {
  return x.image_url ?? x.image_md ?? x.image_sm ?? null;
}
