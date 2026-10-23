// 03 Reloj: se construye después de Tops (Fase 4, paso 3).
import type { Metadata } from "next";

export const metadata: Metadata = { title: "Reloj" };

export default function RelojPage() {
  return (
    <section className="rounded-panel bg-white p-7">
      <h1 className="font-display text-[40px] font-semibold tracking-[-0.04em]">Reloj de escucha</h1>
      <p className="mt-2 text-[15px] text-tinta-2">Próximamente.</p>
    </section>
  );
}
