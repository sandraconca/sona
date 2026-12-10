// Demo pública (10/12/2026): la misma web, sin login y con los datos
// «congelados» el 31/12/2025, leídos de web/demo-data (ver lib/demo.ts e
// ingest/sona_ingest/demo.py). Solo se activa en el proyecto de Vercel de la
// demo, con NEXT_PUBLIC_SONA_DEMO=1; producción no cambia.
//
// Sin dependencias de servidor: lo usan también los componentes de cliente.
export const DEMO = process.env.NEXT_PUBLIC_SONA_DEMO === "1";

/** «Hoy» en la demo: el último día con datos. */
export const DEMO_TODAY = "2025-12-31";

/** Primer día al que se puede navegar con las flechas de periodo. */
export const DEMO_FIRST_DAY = "2023-01-01";

/** Semana que abre la demo (la del 29/12 casi no tiene escuchas): del 22 al 28/12/2025. */
export const DEMO_DEFAULT_WEEK = "2025-12-22";

/** «Ahora» en la demo (31/12/2025, 23:30 en Madrid): el mismo reloj con que se hizo la foto. */
export const DEMO_NOW = "2025-12-31T22:30:00Z";
