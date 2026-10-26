// Imagen de artista, álbum o canción. Si no hay ninguna (ni foto ni portada
// de su álbum más escuchado, que ya rellena la base de datos), muestra la
// inicial sobre un fondo neutro, en vez de un hueco.
//
// `width` = tamaño MÁXIMO en CSS (el de escritorio): con él se elige la
// variante de la imagen (al menos el doble, para pantallas retina; ver
// lib/images.ts). Sin `width`, la grande.
import { sizedImage } from "@/lib/images";

export function Artwork({
  src, alt, name, className, width, height, eager = false,
}: {
  src: string | null;
  alt: string;           // "" si es decorativa (el nombre ya está escrito al lado)
  name: string;          // para la inicial de respaldo
  className: string;     // tamaño y forma (redondo / esquinas)
  width?: number;        // tamaño máximo en CSS (px)
  height?: number;
  eager?: boolean;       // la imagen principal no se retrasa
}) {
  if (src) {
    return (
      <img
        src={sizedImage(src, width ?? 640)!}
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
      className={`flex items-center justify-center bg-elevado font-bold text-texto-2 ${className}`}
    >
      <span style={{ fontSize: height && height > 100 ? 72 : 18 }}>{initial}</span>
    </span>
  );
}
