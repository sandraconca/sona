// Logotipo: un vinilo con el centro en el color de acento. Los colores salen
// de los tokens, así que cambia solo con el tema.
import Link from "next/link";

export function Logo({ small = false }: { small?: boolean }) {
  const size = small ? 24 : 26;
  return (
    <Link href="/" className="flex min-h-11 items-center gap-2 text-texto no-underline">
      <svg width={size} height={size} viewBox="0 0 28 28" aria-hidden="true">
        <circle cx="14" cy="14" r="13" fill="var(--texto)" />
        <circle cx="14" cy="14" r="9" fill="none" stroke="var(--logo-aro)" strokeWidth="0.8" />
        <circle cx="14" cy="14" r="6" fill="none" stroke="var(--logo-aro)" strokeWidth="0.8" />
        <circle cx="14" cy="14" r="3.5" fill="var(--acento)" />
      </svg>
      <span className={`font-bold tracking-[-0.03em] ${small ? "text-lg" : "text-xl"}`}>Sona</span>
    </Link>
  );
}
