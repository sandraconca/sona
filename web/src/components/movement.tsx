// Movimiento en el ranking frente al periodo anterior: símbolo + texto
// (▲ 2, ▼ 1, =, NUEVO), nunca solo color. El texto largo, para lectores de
// pantalla y en el texto emergente.
import { movementLabel } from "@/lib/format";
import type { TopItem } from "@/lib/types";

export function Movement({ item, className = "text-xs" }: { item: Pick<TopItem, "movement" | "movement_n">; className?: string }) {
  const m = movementLabel(item.movement, item.movement_n);
  const isNew = item.movement === "new";
  return (
    <span title={m.title} className={`flex-none font-semibold ${isNew ? "text-acento-texto" : "text-texto-2"} ${className}`}>
      <span aria-hidden="true">{isNew ? "NUEVO" : m.text}</span>
      <span className="sr-only">{m.title}</span>
    </span>
  );
}
