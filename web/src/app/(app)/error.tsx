"use client";
// Si falla la carga de datos de una página, se muestra esto en lugar de una
// pantalla en blanco. El detalle del error queda en los logs del servidor.

export default function Error({ reset }: { error: Error; reset: () => void }) {
  return (
    <section role="alert" className="flex flex-col items-start gap-4 rounded-panel bg-superficie p-6">
      <h2 className="text-[22px] font-bold tracking-[-0.02em]">No se han podido cargar los datos</h2>
      <p className="text-[15px] text-texto-2">
        Puede ser un corte momentáneo de la conexión con la base de datos. Prueba otra vez en unos segundos.
      </p>
      <button
        type="button"
        onClick={reset}
        className="min-h-11 rounded-full bg-boton px-6 text-sm font-semibold text-white"
      >
        Reintentar
      </button>
    </section>
  );
}
