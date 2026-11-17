// Sección Playlists: parámetros de la URL y textos. Funciones puras, probadas
// en playlists.test.ts.
//
// URL: /playlists?m=2026-09   (mes elegido; por defecto, el más reciente)
//
// Tipos de playlist: de momento solo «Obsesiones mensuales». La sección está
// pensada para añadir más (las de estaciones) como otra entrada de KINDS.

import type { MonthlyObsession, PlaylistMonth, SongProblem, SpotifyAuthStatus } from "@/lib/types";

export const KINDS = [
  { key: "obsesiones_mensuales", period: "month", limit: 30, available: true, title: "Obsesiones mensuales", blurb: "Hasta 30 canciones de cada mes, con al menos 2 escuchas." },
  // Preparada para una futura lista anual; aún no se ofrece ni se calcula.
  { key: "obsesiones_anuales", period: "year", limit: 50, available: false, title: "Tu año en 50 canciones", blurb: "Tus 50 canciones más escuchadas de cada año." },
] as const;

const MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
  "octubre", "noviembre", "diciembre"];
const MONTHS_SHORT = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];

/** "septiembre de 2026" */
export function monthLabel(month: string): string {
  const [y, m] = month.split("-").map(Number);
  return `${MONTHS[m - 1]} de ${y}`;
}

export function monthShort(month: string): string {
  return MONTHS_SHORT[Number(month.slice(5, 7)) - 1];
}

/** Nombre de la playlist, en la web y al crearla en Spotify: «octubre 2026».
 *  Formato «mes año» elegido por la propietaria (16/11/2026), el mismo que usa en Spotify. */
export function playlistName(month: string): string {
  const [y, m] = month.split("-").map(Number);
  return `${MONTHS[m - 1]} ${y}`;
}

/** Fechas de una era: «jul 2017 – jun 2019»; la abierta, «jul 2024 – hoy». */
export function eraSpan(from: string, to: string | null): string {
  const short = (d: string) => `${MONTHS_SHORT[Number(d.slice(5, 7)) - 1]} ${d.slice(0, 4)}`;
  return `${short(from)} – ${to ? short(to) : "hoy"}`;
}

/** Mes elegido (?m=AAAA-MM) si existe; si no, el más reciente, incluido el actual. */
export function pickMonth(m: string | undefined, months: PlaylistMonth[]): string | null {
  const wanted = m && /^\d{4}-\d{2}$/.test(m) ? `${m}-01` : null;
  if (wanted && months.some((x) => x.month === wanted)) return wanted;
  return months.at(-1)?.month ?? null;
}

/** Fecha y hora de Madrid en palabras: "4 de noviembre a las 00:00". */
export function madridDateTime(iso: string): string {
  const d = new Date(iso);
  const day = new Intl.DateTimeFormat("es-ES", { timeZone: "Europe/Madrid", day: "numeric", month: "long" }).format(d);
  const time = new Intl.DateTimeFormat("es-ES", { timeZone: "Europe/Madrid", hour: "2-digit", minute: "2-digit" }).format(d);
  return `${day} a las ${time}`;
}

/** Fecha corta de Madrid: "26 oct 2026". */
export function madridDate(iso: string): string {
  return new Intl.DateTimeFormat("es-ES", { timeZone: "Europe/Madrid", day: "numeric", month: "short", year: "numeric" })
    .format(new Date(iso)).replace(".", "");
}

/** Fecha del botón desactivado: "4 nov" (mantiene la zona horaria de Madrid). */
export function playlistAvailableDate(iso: string): string {
  return new Intl.DateTimeFormat("es-ES", { timeZone: "Europe/Madrid", day: "numeric", month: "short" })
    .format(new Date(iso)).replace(".", "");
}

/** Duración de la lista, una vez cada canción; `minutes` son minutos acumulados de escuchas. */
export function playlistDuration(tracks: Pick<MonthlyObsession["tracks"][number], "minutes" | "plays">[]): string {
  const minutes = Math.round(tracks.reduce((sum, t) => sum + (t.plays > 0 ? t.minutes / t.plays : 0), 0));
  if (minutes < 60) return `${minutes} min`;
  return `${Math.floor(minutes / 60)} h${minutes % 60 ? ` ${minutes % 60} min` : ""}`;
}

/** Línea de estado del mes. */
export function stateLine(o: Pick<MonthlyObsession, "state" | "freeze_at" | "frozen_at">): string {
  if (o.state === "en_curso") return `Puedes guardarla ya y volver a guardar sus cambios. La selección definitiva se congelará el ${madridDateTime(o.freeze_at)}.`;
  if (o.state === "pendiente") {
    return `Puedes guardarla mientras entran las últimas escuchas. La selección definitiva se congelará el ${madridDateTime(o.freeze_at)}.`;
  }
  return `Selección congelada el ${madridDate(o.frozen_at!)}: así quedó el mes.`;
}

/** Aviso de empate en el corte, solo cuando afecta al puesto 30. */
export function tieText(tie: MonthlyObsession["tie"]): string | null {
  if (!tie || tie.cut_plays === null || tie.tied_total === null || tie.tied_in === null) return null;
  if (tie.tied_total <= tie.tied_in) return null;
  const n = tie.cut_plays;
  return `Empate en el puesto 30: ${tie.tied_total} canciones tienen ${n} ${n === 1 ? "escucha" : "escuchas"} y entran ` +
    `${tie.tied_in}, por minutos escuchados y, si siguen empatadas, por la escucha más reciente.`;
}

const REASONS: Record<SongProblem["reason"], string> = {
  sin_id: "sin ID de Spotify",
  no_existe: "Spotify no la encuentra",
  no_disponible: "no disponible en Spotify España",
};

export function reasonText(r: SongProblem["reason"]): string {
  return REASONS[r];
}

/** Aviso sobre la autorización de Spotify (o null si todo está bien). */
export function authNotice(a: SpotifyAuthStatus, now: Date = new Date()): { level: "error" | "aviso"; text: string } | null {
  if (a.auth_error) {
    return { level: "error", text: "Spotify ha dejado de aceptar la autorización de Sona (caduca a los 6 meses). Vuelve a autorizar para crear playlists." };
  }
  if (!a.can_create_playlists) {
    return { level: "error", text: "Falta autorizar en Spotify el permiso para crear playlists privadas." };
  }
  if (a.expires_at) {
    const days = Math.ceil((new Date(a.expires_at).getTime() - now.getTime()) / 86_400_000);
    if (days <= 30) {
      return {
        level: days <= 0 ? "error" : "aviso",
        text: days <= 0 ? "La autorización de Spotify ha caducado. Vuelve a autorizar para crear playlists."
          : `La autorización de Spotify caduca en ${days} ${days === 1 ? "día" : "días"} (el ${madridDate(a.expires_at)}). Renuévala antes para no interrumpir nada.`,
      };
    }
  }
  // No bloquea: las privadas se siguen guardando; solo falla al cambiar una que hayas hecho pública
  if (a.can_modify_public === false) {
    return { level: "aviso", text: "Para guardar cambios en una playlist que hayas hecho pública en Spotify, vuelve a autorizar Spotify en Sona." };
  }
  return null;
}
