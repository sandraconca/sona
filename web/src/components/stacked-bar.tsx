// Barra apilada por macrogénero ("Tu mezcla", "Tu día en géneros", los
// géneros de un año…). HTML/CSS, sin librería.
// Accesible: el conjunto es role="img" con un aria-label que dice todos los
// porcentajes; cada segmento lleva además su texto emergente. Los segmentos
// anchos muestran su % (texto con contraste ≥ 4,5:1 sobre todos los colores).
import { GROUPS, type GenreGroup } from "@/lib/genres";

export type Segment = { key: GenreGroup; pct: number };

export function StackedBar({
  segments, label, height = 34, minLabel = 7, dimOthersThan,
}: {
  segments: Segment[];          // porcentajes (0–100) por grupo
  label: string;                // p. ej. "Octubre" (va al principio del aria-label)
  height?: number;
  minLabel?: number;            // % mínimo para escribir la cifra dentro
  dimOthersThan?: GenreGroup;   // resalta un grupo atenuando el resto
}) {
  const visible = GROUPS.map((g) => ({ ...g, pct: segments.find((s) => s.key === g.key)?.pct ?? 0 })).filter((g) => g.pct > 0);
  const aria = `${label}: ${visible.map((g) => `${g.label} ${Math.round(g.pct)} %`).join(", ")}`;
  return (
    <div role="img" aria-label={aria} className="flex w-full gap-0.5 overflow-hidden rounded-lg" style={{ height }}>
      {visible.map((g) => (
        <div
          key={g.key}
          title={`${g.label}: ${Math.round(g.pct)} %`}
          className="flex min-w-0 items-center justify-center text-xs font-bold text-texto-segmento"
          style={{
            width: `${g.pct}%`,
            background: g.color,
            opacity: dimOthersThan && dimOthersThan !== g.key ? 0.38 : 1,
          }}
        >
          {/* Los segmentos atenuados no llevan cifra: su texto no llegaría a 4,5:1 (la tienen en el texto emergente y el aria-label) */}
          {g.pct >= minLabel && height >= 24 && !(dimOthersThan && dimOthersThan !== g.key) ? `${Math.round(g.pct)} %` : ""}
        </div>
      ))}
    </div>
  );
}
