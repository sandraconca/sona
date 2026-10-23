// Color ambiental: un degradado muy tenue detrás de la cabecera de la página
// con dos tonos de una portada (la obsesión en Resumen, el nº 1 en Tops).
// Se pinta detrás de todo (-z-10) dentro del contenedor "relative isolate"
// del layout. Los gráficos NO cambian de color: esto es solo ambiente.
import { coverTones, type Rgb } from "@/lib/cover-tones";

const rgb = ([r, g, b]: Rgb, alpha: string) => `rgb(${r} ${g} ${b} / var(${alpha}))`;

export async function Ambient({ src }: { src: string | null | undefined }) {
  const tones = src ? await coverTones(src) : null;
  if (!tones) return null;

  const [a, b] = tones;
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-[480px]"
      style={{
        backgroundImage:
          `radial-gradient(min(900px, 110vw) 380px at 12% -5%, ${rgb(a, "--ambiente-alfa")}, transparent 70%), ` +
          `radial-gradient(min(700px, 90vw) 340px at 75% -5%, ${rgb(b, "--ambiente-alfa-2")}, transparent 70%)`,
      }}
    />
  );
}
