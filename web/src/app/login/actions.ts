"use server";
// Acciones del servidor para entrar y salir. Se ejecutan SOLO en el servidor:
// el navegador envía el formulario y recibe el resultado.

import { headers } from "next/headers";
import { redirect } from "next/navigation";

import { createClient } from "@/lib/supabase/server";

export type LoginState = { status: "idle" | "sent" | "error"; message?: string };

export async function sendMagicLink(_prev: LoginState, formData: FormData): Promise<LoginState> {
  const email = String(formData.get("email") ?? "").trim().toLowerCase();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    return { status: "error", message: "Escribe un correo electrónico válido." };
  }

  // A dónde vuelve el enlace del correo: esta misma web (local o Vercel).
  const h = await headers();
  const host = h.get("x-forwarded-host") ?? h.get("host");
  const proto = h.get("x-forwarded-proto") ?? (host?.startsWith("localhost") ? "http" : "https");
  const origin = `${proto}://${host}`;

  const supabase = await createClient();
  const { error } = await supabase.auth.signInWithOtp({
    email,
    options: {
      shouldCreateUser: false, // los registros están desactivados: solo entra la propietaria
      emailRedirectTo: `${origin}/auth/callback`,
    },
  });

  if (error) {
    console.error("[sona] signInWithOtp:", error.message);
    // Mensaje deliberadamente genérico: no revela si el correo existe.
    return {
      status: "error",
      message: error.status === 429
        ? "Has pedido demasiados enlaces. Espera unos minutos y vuelve a intentarlo."
        : "No se ha podido enviar el enlace. Revisa el correo y vuelve a intentarlo.",
    };
  }
  return { status: "sent" };
}

export async function signOut() {
  const supabase = await createClient();
  await supabase.auth.signOut();
  redirect("/login");
}
