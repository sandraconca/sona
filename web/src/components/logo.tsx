// Logotipo: un vinilo oscuro con el centro en el color de acento.
import Link from "next/link";

export function Logo({ small = false }: { small?: boolean }) {
  const size = small ? 28 : 32;
  return (
    <Link href="/" className="flex min-h-11 items-center gap-2.5 text-tinta no-underline hover:text-tinta">
      <svg width={size} height={size} viewBox="0 0 30 30" aria-hidden="true">
        <circle cx="15" cy="15" r="14" fill="#1F1B2E" />
        <circle cx="15" cy="15" r="10" fill="none" stroke="#4A4462" strokeWidth="0.8" />
        <circle cx="15" cy="15" r="7" fill="none" stroke="#4A4462" strokeWidth="0.8" />
        <circle cx="15" cy="15" r="4" fill="#7486DC" />
      </svg>
      <span className={`font-display font-bold tracking-[-0.04em] ${small ? "text-[23px]" : "text-[26px]"}`}>Sona</span>
    </Link>
  );
}
