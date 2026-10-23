// 02 Tops: se construye después del Resumen (Fase 4, paso 2).
import type { Metadata } from "next";

export const metadata: Metadata = { title: "Tops" };

export default function TopsPage() {
  return (
    <section className="rounded-panel bg-white p-7">
      <h1 className="font-display text-[40px] font-semibold tracking-[-0.04em]">Tops</h1>
      <p className="mt-2 text-[15px] text-tinta-2">Próximamente.</p>
    </section>
  );
}
