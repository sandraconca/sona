"use client";
// Poner o cambiar la contraseña. Incluye el correo en un campo de solo
// lectura (autoComplete="username") para que el gestor de contraseñas del
// navegador o del iPhone la guarde asociada a tu cuenta.

import { useActionState } from "react";

import { changePassword, type PasswordState } from "@/app/login/actions";

const initial: PasswordState = { status: "idle" };
const INPUT =
  "min-h-12 rounded-full border border-divisor bg-superficie px-5 text-base text-texto placeholder:text-texto-2";
const LABEL = "text-xs font-semibold uppercase tracking-[0.1em] text-texto-2";

export function PasswordForm({ email }: { email: string }) {
  const [state, action, pending] = useActionState(changePassword, initial);

  if (state.status === "done") {
    return (
      <div role="status" className="flex flex-col gap-2 rounded-panel bg-superficie p-5">
        <p className="text-lg font-bold">Contraseña guardada</p>
        <p className="text-[15px] text-texto-2">
          Ya puedes entrar con tu correo y esta contraseña en cualquier navegador, también en el móvil.
        </p>
      </div>
    );
  }

  return (
    <form action={action} className="flex max-w-[420px] flex-col gap-4">
      <label htmlFor="user" className={LABEL}>Correo</label>
      <input id="user" name="username" type="email" value={email} readOnly autoComplete="username" className={`${INPUT} text-texto-2`} />
      <label htmlFor="password" className={LABEL}>Nueva contraseña</label>
      <input
        id="password" name="password" type="password" required minLength={12} autoComplete="new-password"
        aria-describedby="pw-help" className={INPUT}
      />
      <p id="pw-help" className="-mt-2 text-[13px] text-texto-2">Al menos 12 caracteres. Mejor una frase que una palabra.</p>
      <label htmlFor="confirm" className={LABEL}>Repítela</label>
      <input id="confirm" name="confirm" type="password" required minLength={12} autoComplete="new-password" className={INPUT} />
      {state.status === "error" && <p role="alert" className="text-sm font-medium text-texto">{state.message}</p>}
      <button type="submit" disabled={pending} className="min-h-12 rounded-full bg-boton px-6 text-[15px] font-semibold text-white disabled:opacity-60">
        {pending ? "Guardando…" : "Guardar contraseña"}
      </button>
    </form>
  );
}
