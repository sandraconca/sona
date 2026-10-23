// Página de acceso: un correo y un botón. Sin contraseñas (enlace mágico).
import type { Metadata } from "next";
import { Suspense } from "react";

import { Logo } from "@/components/logo";

import { LoginForm } from "./login-form";

export const metadata: Metadata = { title: "Entrar" };

export default function LoginPage({ searchParams }: { searchParams: Promise<{ error?: string }> }) {
  return (
    <main className="mx-auto flex min-h-dvh max-w-[420px] flex-col justify-center gap-10 px-6 py-12">
      <Logo />
      <div className="flex flex-col gap-3">
        <h1 className="font-display text-[44px] font-semibold leading-[0.95] tracking-[-0.045em]">Entrar en Sona</h1>
        <p className="text-[15px] text-tinta-2">Te enviaré un enlace de acceso a tu correo.</p>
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
