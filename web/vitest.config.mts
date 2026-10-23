import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

// Tests de las funciones puras (fechas, formatos…). Sin navegador.
export default defineConfig({
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  test: { environment: "node", include: ["src/**/*.test.ts"] },
});
