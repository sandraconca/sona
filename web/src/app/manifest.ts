// Manifest de la app instalable («Añadir a pantalla de inicio»): nombre, iconos
// del kit del logo «Onda» y modo standalone (sin barras del navegador).
// Next lo sirve en /manifest.webmanifest y añade el <link> en el <head>.
import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Sona",
    short_name: "Sona",
    description: "Tu escucha musical, día a día.",
    lang: "es",
    start_url: "/",
    scope: "/",
    display: "standalone",
    background_color: "#0B0B0D",
    theme_color: "#0B0B0D",
    icons: [
      { src: "/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
