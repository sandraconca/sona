// Estado inicial; el cliente comprueba si hay una nueva versión de los datos.
// En la demo, en su lugar, un aviso fijo: datos reales y solo lectura.
import { DataFreshness } from "@/components/data-freshness";
import { getUpdatedAt } from "@/lib/data";
import { DEMO } from "@/lib/demo-config";

export async function UpdatedAt() {
  if (DEMO) return <DemoNotice />;
  const u = await getUpdatedAt();
  return <DataFreshness initial={u} />;
}

function DemoNotice() {
  return (
    <p role="note" className="text-xs text-texto-2 md:text-[13px]">
      <span className="font-semibold text-texto">Demo</span> · Datos reales de escucha · Solo lectura ·{" "}
      <a href="https://github.com/sandraconca/sona" className="font-semibold text-acento-texto underline-offset-2 hover:underline">
        Código en GitHub
      </a>
    </p>
  );
}
