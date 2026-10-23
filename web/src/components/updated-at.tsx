// "Last.fm + Spotify · actualizado hace X": desde el último refresco de la
// analítica que hace el cron de GitHub (no desde la carga de la página).
import { RelativeTime } from "@/components/relative-time";
import { getUpdatedAt } from "@/lib/data";

export async function UpdatedAt() {
  const u = await getUpdatedAt();
  const at = u.analytics_refreshed_at;
  return (
    <span>
      Last.fm + Spotify · {at ? <RelativeTime iso={at} prefix="actualizado " /> : "sin actualizar todavía"}
    </span>
  );
}
