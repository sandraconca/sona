// Imagen de artista, álbum o canción. Si todavía no hay foto (el
// enriquecimiento con Spotify va por tandas diarias), muestra la inicial
// sobre un color derivado del nombre, en vez de un hueco gris.

const TINTS = ["#D2D6F3", "#A9B1EA", "#F2B497", "#DCD9E6", "#C9C4DA"];

function tintFor(name: string) {
  let h = 0;
  for (const ch of name) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return TINTS[h % TINTS.length];
}

export function Artwork({
  src, alt, name, className, width, height, eager = false,
}: {
  src: string | null;
  alt: string;           // "" si es decorativa (el nombre ya está escrito al lado)
  name: string;          // para la inicial y el color de respaldo
  className: string;     // tamaño y forma (redondo / esquinas)
  width?: number;
  height?: number;
  eager?: boolean;       // la imagen principal no se retrasa
}) {
  if (src) {
    return (
      <img
        src={src}
        alt={alt}
        width={width}
        height={height}
        loading={eager ? "eager" : "lazy"}
        className={`object-cover ${className}`}
      />
    );
  }
  const initial = (name.trim()[0] ?? "?").toUpperCase();
  return (
    <span
      role={alt ? "img" : undefined}
      aria-label={alt || undefined}
      aria-hidden={alt ? undefined : true}
      className={`flex items-center justify-center font-display font-semibold text-tinta/70 ${className}`}
      style={{ background: tintFor(name) }}
    >
      <span style={{ fontSize: height && height > 100 ? 72 : 18 }}>{initial}</span>
    </span>
  );
}
