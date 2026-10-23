import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Cache Components: el contenido que depende de la sesión se transmite por
  // partes (Suspense) y los datos se cachean con "use cache: private".
  cacheComponents: true,
  partialPrefetching: true,
  // Usamos <img> normal con el tamaño justo que da Spotify / Last.fm:
  // sin el optimizador de imágenes de Vercel (ni coste ni límites).
  images: { unoptimized: true },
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
