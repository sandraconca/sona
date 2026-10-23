// "Last.fm + Spotify · actualizado hace X": desde el último refresco de la
// analítica que hace el cron de GitHub (no desde la carga de la página).
import { getUpdatedAt } from "@/lib/data";
import { relativeTime } from "@/lib/format";

export async function UpdatedAt() {
  const u = await getUpdatedAt();
  const at = u.analytics_refreshed_at;
  return (
    <span>
      Last.fm + Spotify ·{" "}
      {at ? (
        <time dateTime={at} title={new Date(at).toLocaleString("es-ES", { timeZone: "Europe/Madrid" })}>
          actualizado {relativeTime(at)}
        </time>
      ) : (
        "sin actualizar todavía"
      )}
    </span>
  );
}
