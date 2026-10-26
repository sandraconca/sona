// Estado inicial; el cliente comprueba si hay una nueva versión de los datos.
import { DataFreshness } from "@/components/data-freshness";
import { getUpdatedAt } from "@/lib/data";

export async function UpdatedAt() {
  const u = await getUpdatedAt();
  return <DataFreshness initial={u} />;
}
