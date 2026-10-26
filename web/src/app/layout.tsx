// Layout raíz: idioma, tipografía, tema y metadatos. Las páginas con datos
// viven en el grupo (app)/, que añade la barra superior y la navegación.
import type { Metadata, Viewport } from "next";
import { Inter } from "next/font/google";

import { ThemeScript } from "@/components/theme-script";

import "./globals.css";

// next/font descarga la fuente al compilar y la sirve desde la propia web:
// el navegador no llama a Google Fonts. En Apple se usa la del sistema.
const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });

export const metadata: Metadata = {
  title: { default: "Sona", template: "%s · Sona" },
  description: "Tu escucha musical, día a día.",
  robots: { index: false, follow: false }, // web privada: que no la indexen
  // iPhone: al añadirla a la pantalla de inicio se abre a pantalla completa,
  // con la barra de estado transparente sobre la cabecera (ver safe-area en
  // la barra superior). El icono es app/apple-icon.png.
  appleWebApp: { capable: true, title: "Sona", statusBarStyle: "black-translucent" },
};

export const viewport: Viewport = {
  // "cover": la web ocupa también la zona de la muesca y de la barra de inicio;
  // cada elemento fijo deja su margen con env(safe-area-inset-*).
  viewportFit: "cover",
  // Color de la barra del navegador en móvil, según el tema del sistema
  themeColor: [
    { media: "(prefers-color-scheme: dark)", color: "#0B0B0D" },
    { media: "(prefers-color-scheme: light)", color: "#F7F7F9" },
  ],
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    // suppressHydrationWarning: el script del tema añade data-theme antes de que
    // React arranque, y eso no es un error.
    <html lang="es" className={inter.variable} suppressHydrationWarning>
      <head>
        <ThemeScript />
      </head>
      <body className="min-h-dvh bg-fondo text-texto">{children}</body>
    </html>
  );
}
