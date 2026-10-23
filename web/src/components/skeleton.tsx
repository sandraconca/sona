// Esqueletos de carga: bloques grises con la forma de lo que va a llegar,
// para que la página no "salte" cuando aparecen los datos.

export function Bone({ className = "" }: { className?: string }) {
  return <div aria-hidden="true" className={`rounded-xl bg-tinta/[0.07] motion-safe:animate-pulse ${className}`} />;
}

/** Envoltorio accesible: anuncia "Cargando…" una sola vez. */
export function Loading({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div role="status" aria-label={`Cargando ${label}`}>
      {children}
    </div>
  );
}
