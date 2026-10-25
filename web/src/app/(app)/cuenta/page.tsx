// Cuenta: poner o cambiar la contraseña (con la sesión abierta).
// La contraseña la guarda Supabase Auth (cifrada); la web nunca la almacena.
import type { Metadata } from "next";
import { Suspense } from "react";

import { Bone } from "@/components/skeleton";
import { createClient } from "@/lib/supabase/server";

import { PasswordForm } from "./password-form";

export const metadata: Metadata = { title: "Cuenta" };

async function AccountEmail() {
  const supabase = await createClient();
  const { data } = await supabase.auth.getUser();
  return <PasswordForm email={data.user?.email ?? ""} />;
}

export default function CuentaPage() {
  return (
    <>
      <div>
        <p className="mb-1 text-[13px] font-medium text-texto-2 md:mb-1.5 md:text-sm">Cuenta</p>
        <h1 className="text-[30px] font-bold leading-[1.1] tracking-[-0.025em] md:text-4xl">Cambiar contraseña</h1>
        <p className="mt-2 max-w-[560px] text-[15px] text-texto-2">
          Con ella entras con tu correo y contraseña en cualquier navegador. Si algún día la olvidas, en la página de
          entrada puedes pedir un enlace por correo y ponerte otra aquí.
        </p>
      </div>
      <Suspense fallback={<Bone className="h-[320px] max-w-[420px] rounded-panel" />}>
        <AccountEmail />
      </Suspense>
    </>
  );
}
