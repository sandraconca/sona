// Logotipo oficial "Onda" (kit en docs/brand/sona-logo/): una S de trazo
// redondeado con un punto. La S usa currentColor (el color del texto) y el
// punto el acento del tema (#FA2D48 en oscuro, #D81F41 en claro), así que
// cambia solo con el tema. Mismo dibujo que sona-mark.svg, pero inline.
import Link from "next/link";

export function SonaMark({ height }: { height: number }) {
  return (
    <svg height={height} width={(height * 60) / 74} viewBox="20 15 60 74" aria-hidden="true" className="flex-none">
      <path
        d="M71 30 C64 20 39 21 39 36 C39 50 71 47 71 62 C71 76 49 79 41 70"
        fill="none" stroke="currentColor" strokeWidth="11" strokeLinecap="round" strokeLinejoin="round"
      />
      <circle cx="30" cy="78" r="7" fill="var(--acento)" />
    </svg>
  );
}

export function Logo({ small = false }: { small?: boolean }) {
  return (
    <Link href="/" className="flex min-h-11 items-center gap-2 text-texto no-underline">
      <SonaMark height={small ? 24 : 28} />
      <span className={`font-bold tracking-[-0.03em] ${small ? "text-lg" : "text-xl"}`}>Sona</span>
    </Link>
  );
}
