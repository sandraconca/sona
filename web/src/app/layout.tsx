// Layout raíz: idioma, tipografías y metadatos. Las páginas con datos viven
// en el grupo (app)/, que añade la cabecera y la navegación.
import type { Metadata, Viewport } from "next";
import { Bricolage_Grotesque, DM_Sans } from "next/font/google";

import "./globals.css";

// next/font descarga las fuentes al compilar y las sirve desde la propia web:
// el navegador no llama a Google Fonts.
const bricolage = Bricolage_Grotesque({ subsets: ["latin"], variable: "--font-bricolage", display: "swap" });
const dmSans = DM_Sans({ subsets: ["latin"], variable: "--font-dm-sans", display: "swap" });

export const metadata: Metadata = {
  title: { default: "Sona", template: "%s · Sona" },
  description: "Tu escucha musical, día a día.",
  robots: { index: false, follow: false }, // web privada: que no la indexen
};

export const viewport: Viewport = {
  themeColor: "#ECEAF4",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="es" className={`${bricolage.variable} ${dmSans.variable}`}>
      <body className="min-h-dvh bg-lavanda text-tinta">{children}</body>
    </html>
  );
}
