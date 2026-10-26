// Página de acceso: correo y contraseña (y, como alternativa, enlace por correo).
import type { Metadata } from "next";
import { Suspense } from "react";

import { Logo } from "@/components/logo";

import { LoginForm } from "./login-form";

export const metadata: Metadata = { title: "Entrar" };

export default function LoginPage({ searchParams }: { searchParams: Promise<{ error?: string }> }) {
  return (
    <main className="mx-auto flex min-h-dvh max-w-[420px] flex-col justify-center gap-10 px-6 pb-[calc(3rem+env(safe-area-inset-bottom))] pt-[calc(3rem+env(safe-area-inset-top))]">
      <Logo />
      <div className="flex flex-col gap-3">
        <h1 className="text-[40px] font-bold leading-[1.05] tracking-[-0.03em]">Entrar en Sona</h1>
        <p className="text-[15px] text-texto-2">Con tu correo y tu contraseña.</p>
      </div>
      {/* Leer la URL (searchParams) es un dato de la petición: va dentro de Suspense */}
      <Suspense fallback={<div className="h-40" />}>
        <LoginFormWithParams searchParams={searchParams} />
      </Suspense>
    </main>
  );
}

async function LoginFormWithParams({ searchParams }: { searchParams: Promise<{ error?: string }> }) {
  const { error } = await searchParams;
  return <LoginForm hadError={Boolean(error)} />;
}
