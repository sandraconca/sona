"use client";
// Formulario de acceso. Es un componente de cliente solo para mostrar el
// estado (enviando / enviado / error); el envío lo resuelve la acción del servidor.

import { useActionState } from "react";

import { sendMagicLink, type LoginState } from "./actions";

const initial: LoginState = { status: "idle" };

export function LoginForm({ hadError }: { hadError: boolean }) {
  const [state, action, pending] = useActionState(sendMagicLink, initial);

  if (state.status === "sent") {
    return (
      <div role="status" className="flex flex-col gap-3">
        <p className="text-2xl font-bold tracking-[-0.03em]">Revisa tu correo</p>
        <p className="text-[15px] text-texto-2">
          Te he enviado un enlace para entrar. Ábrelo <strong className="text-texto">en este mismo navegador</strong>:
          el enlace solo funciona donde lo pediste.
        </p>
      </div>
    );
  }

  return (
    <form action={action} className="flex flex-col gap-4">
      {hadError && state.status === "idle" && (
        <p role="alert" className="rounded-2xl bg-superficie px-4 py-3 text-sm text-texto">
          El enlace no es válido o ha caducado. Pide otro.
        </p>
      )}
      <label htmlFor="email" className="text-xs font-semibold uppercase tracking-[0.1em] text-texto-2">
        Correo electrónico
      </label>
      <input
        id="email"
        name="email"
        type="email"
        required
        autoComplete="email"
        inputMode="email"
        placeholder="tu@correo.com"
        aria-invalid={state.status === "error"}
        aria-describedby={state.status === "error" ? "login-error" : undefined}
        className="min-h-12 rounded-full border border-divisor bg-superficie px-5 text-base text-texto placeholder:text-texto-2"
      />
      {state.status === "error" && (
        <p id="login-error" role="alert" className="text-sm font-medium text-texto">
          {state.message}
        </p>
      )}
      <button
        type="submit"
        disabled={pending}
        className="min-h-12 rounded-full bg-boton px-6 text-[15px] font-semibold text-white disabled:opacity-60"
      >
        {pending ? "Enviando…" : "Enviarme el enlace"}
      </button>
    </form>
  );
}
