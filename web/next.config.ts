import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Cache Components: el contenido que depende de la sesión se transmite por
  // partes (Suspense) y los datos se cachean con "use cache: private".
  cacheComponents: true,
  partialPrefetching: true,
  experimental: {
    // Las páginas ya visitadas se reutilizan en el navegador durante 5 minutos
    // (lo mismo que dura la caché de los datos): volver a una sección es
    // instantáneo. Pasado ese tiempo se vuelven a pedir al servidor.
    staleTimes: { dynamic: 300 },
  },
  // Usamos <img> normal con el tamaño justo que da Spotify / Last.fm:
  // sin el optimizador de imágenes de Vercel (ni coste ni límites).
  images: { unoptimized: true },
  // Demo pública: la foto de los datos (web/demo-data) viaja con las funciones
  // del servidor, que la leen del disco (ver lib/demo.ts)
  outputFileTracingIncludes: { "/**": ["./demo-data/**"] },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
