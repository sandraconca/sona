// 03 Reloj: se construye después de Tops (Fase 4, paso 3).
import type { Metadata } from "next";

export const metadata: Metadata = { title: "Reloj" };

export default function RelojPage() {
  return (
    <section className="rounded-panel bg-superficie p-6">
      <h1 className="text-4xl font-bold tracking-[-0.025em]">Reloj de escucha</h1>
      <p className="mt-2 text-[15px] text-texto-2">Próximamente.</p>
    </section>
  );
}
