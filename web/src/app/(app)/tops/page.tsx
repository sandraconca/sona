// 02 Tops: se construye después del Resumen (Fase 4, paso 2).
import type { Metadata } from "next";

export const metadata: Metadata = { title: "Tops" };

export default function TopsPage() {
  return (
    <section className="rounded-panel bg-superficie p-6">
      <h1 className="text-4xl font-bold tracking-[-0.025em]">Tops</h1>
      <p className="mt-2 text-[15px] text-texto-2">Próximamente.</p>
    </section>
  );
}
