"use server";
// Acciones del servidor para entrar y salir. Se ejecutan SOLO en el servidor:
// el navegador envía el formulario y recibe el resultado.

import { headers } from "next/headers";
import { redirect } from "next/navigation";

import { createClient } from "@/lib/supabase/server";

export type LoginState = { status: "idle" | "sent" | "error"; message?: string; email?: string };

/** Envía el correo de acceso, que trae a la vez un CÓDIGO de 6 dígitos y un
 *  enlace (los dos los pone la plantilla «Magic Link» de Supabase). El código
 *  sirve en cualquier sitio, también en la app instalada del iPhone, que no
 *  comparte sesión con Safari (donde se abriría el enlace). */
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
        ? "Has pedido demasiados correos. Espera unos minutos y vuelve a intentarlo."
        : "No se ha podido enviar el correo. Revisa la dirección y vuelve a intentarlo.",
    };
  }
  return { status: "sent", email };
}

/** Entrar con el código del correo (OTP de Supabase). */
export async function verifyCode(_prev: LoginState, formData: FormData): Promise<LoginState> {
  const email = String(formData.get("email") ?? "").trim().toLowerCase();
  const token = String(formData.get("code") ?? "").replace(/\s/g, "");
  // 6 dígitos (por si algún día se cambia la longitud en Supabase, se aceptan hasta 10)
  if (!/^\d{6,10}$/.test(token)) {
    return { status: "sent", email, message: "Escribe los 6 dígitos del código." };
  }
  const supabase = await createClient();
  const { error } = await supabase.auth.verifyOtp({ email, token, type: "email" });
  if (error) {
    console.error("[sona] verifyOtp:", error.message);
    return {
      status: "sent",
      email,
      message: error.status === 429
        ? "Demasiados intentos. Espera unos minutos y vuelve a intentarlo."
        : "El código no es válido o ha caducado. Usa el del último correo o pide otro.",
    };
  }
  redirect("/");
}

/** Entrar con correo y contraseña (forma principal desde el 25/10/2026). */
export async function signInWithPassword(_prev: LoginState, formData: FormData): Promise<LoginState> {
  const email = String(formData.get("email") ?? "").trim().toLowerCase();
  const password = String(formData.get("password") ?? "");
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) || !password) {
    return { status: "error", message: "Escribe tu correo y tu contraseña." };
  }
  const supabase = await createClient();
  const { error } = await supabase.auth.signInWithPassword({ email, password });
  if (error) {
    console.error("[sona] signInWithPassword:", error.message);
    // Mensaje genérico: no revela si el correo existe ni cuál de los dos falla
    return {
      status: "error",
      message: error.status === 429
        ? "Demasiados intentos. Espera unos minutos y vuelve a intentarlo."
        : "Correo o contraseña incorrectos.",
    };
  }
  redirect("/");
}

export type PasswordState = { status: "idle" | "done" | "error"; message?: string };

const MIN_PASSWORD = 12;

/** Poner o cambiar la contraseña (con la sesión abierta). */
export async function changePassword(_prev: PasswordState, formData: FormData): Promise<PasswordState> {
  const password = String(formData.get("password") ?? "");
  const confirm = String(formData.get("confirm") ?? "");
  if (password.length < MIN_PASSWORD) {
    return { status: "error", message: `La contraseña debe tener al menos ${MIN_PASSWORD} caracteres.` };
  }
  if (password !== confirm) {
    return { status: "error", message: "Las dos contraseñas no coinciden." };
  }
  const supabase = await createClient();
  const { error } = await supabase.auth.updateUser({ password });
  if (error) {
    console.error("[sona] updateUser(password):", error.message);
    return {
      status: "error",
      message: error.code === "same_password"
        ? "Es la misma contraseña que ya tenías."
        : error.code === "weak_password"
          ? "Esa contraseña es demasiado débil: prueba con una más larga."
          : "No se ha podido guardar la contraseña. Vuelve a intentarlo.",
    };
  }
  return { status: "done" };
}

export async function signOut() {
  const supabase = await createClient();
  await supabase.auth.signOut();
  redirect("/login");
}
