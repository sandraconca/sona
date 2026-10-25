// Macrogéneros y sus 7 grupos de color (paleta fija en toda la app; LEEME
// de la Fase 5). La base guarda 12 macrogéneros más "Sin género"; los seis
// grandes tienen color propio y el resto comparte el gris de "Resto".

export type GenreGroup = "indie" | "pop" | "electronica" | "folk" | "rock" | "latina" | "resto";

export const GROUPS: { key: GenreGroup; label: string; short: string; color: string }[] = [
  { key: "indie", label: "Indie y alternativa", short: "Indie", color: "var(--genero-indie)" },
  { key: "pop", label: "Pop", short: "Pop", color: "var(--genero-pop)" },
  { key: "electronica", label: "Electrónica y baile", short: "Electrónica", color: "var(--genero-electronica)" },
  { key: "folk", label: "Folk, country y cantautor", short: "Folk", color: "var(--genero-folk)" },
  { key: "rock", label: "Rock y punk", short: "Rock", color: "var(--genero-rock)" },
  { key: "latina", label: "Latina, urbana y flamenco", short: "Latina", color: "var(--genero-latina)" },
  { key: "resto", label: "Resto de géneros", short: "Resto", color: "var(--genero-resto)" },
];

const BY_MACRO: Record<string, GenreGroup> = {
  "Indie y alternativa": "indie",
  Pop: "pop",
  "Electrónica y baile": "electronica",
  "Folk, country y cantautor": "folk",
  "Rock y punk": "rock",
  "Latina, urbana y flamenco": "latina",
};

/** Grupo de color de un macrogénero (hip hop, R&B, ambient… → "resto"). */
export function groupOf(macro: string | null | undefined): GenreGroup {
  return (macro && BY_MACRO[macro]) || "resto";
}

export function groupInfo(key: GenreGroup) {
  return GROUPS.find((g) => g.key === key)!;
}

/** Suma por grupo unas cantidades por macrogénero (en el orden de GROUPS). */
export function sumByGroup(rows: { macro: string; value: number }[]): { key: GenreGroup; value: number }[] {
  const acc = new Map<GenreGroup, number>(GROUPS.map((g) => [g.key, 0]));
  for (const r of rows) acc.set(groupOf(r.macro), acc.get(groupOf(r.macro))! + r.value);
  return GROUPS.map((g) => ({ key: g.key, value: acc.get(g.key)! }));
}
