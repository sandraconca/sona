"use client";
// Formulario de acceso. Por defecto, correo y contraseña. Como alternativa
// (contraseña olvidada, o aún sin contraseña), el enlace por correo de antes.
// Es un componente de cliente solo para mostrar el estado (enviando /
// enviado / error); el envío lo resuelven las acciones del servidor.

import { useActionState, useState } from "react";

import { sendMagicLink, signInWithPassword, type LoginState } from "./actions";

const initial: LoginState = { status: "idle" };

const INPUT =
  "min-h-12 rounded-full border border-divisor bg-superficie px-5 text-base text-texto placeholder:text-texto-2";
const LABEL = "text-xs font-semibold uppercase tracking-[0.1em] text-texto-2";
const BUTTON = "min-h-12 rounded-full bg-boton px-6 text-[15px] font-semibold text-white disabled:opacity-60";
const LINK_BUTTON = "min-h-11 self-start text-sm font-semibold text-acento-texto underline-offset-4 hover:underline";

function PasswordForm({ hadError, onUseLink }: { hadError: boolean; onUseLink: () => void }) {
  const [state, action, pending] = useActionState(signInWithPassword, initial);
  return (
    <form action={action} className="flex flex-col gap-4">
      {hadError && state.status === "idle" && (
        <p role="alert" className="rounded-2xl bg-superficie px-4 py-3 text-sm text-texto">
          El enlace no es válido o ha caducado. Entra con tu contraseña o pide otro enlace.
        </p>
      )}
      <label htmlFor="email" className={LABEL}>Correo electrónico</label>
      <input
        id="email" name="email" type="email" required autoComplete="username" inputMode="email"
        placeholder="tu@correo.com" className={INPUT}
      />
      <label htmlFor="password" className={LABEL}>Contraseña</label>
      <input
        id="password" name="password" type="password" required autoComplete="current-password"
        aria-invalid={state.status === "error"}
        aria-describedby={state.status === "error" ? "login-error" : undefined}
        className={INPUT}
      />
      {state.status === "error" && (
        <p id="login-error" role="alert" className="text-sm font-medium text-texto">{state.message}</p>
      )}
      <button type="submit" disabled={pending} className={BUTTON}>{pending ? "Entrando…" : "Entrar"}</button>
      <button type="button" onClick={onUseLink} className={LINK_BUTTON}>
        ¿Sin contraseña? Te envío un enlace por correo
      </button>
    </form>
  );
}

function MagicLinkForm({ onUsePassword }: { onUsePassword: () => void }) {
  const [state, action, pending] = useActionState(sendMagicLink, initial);

  if (state.status === "sent") {
    return (
      <div role="status" className="flex flex-col gap-3">
        <p className="text-2xl font-bold tracking-[-0.03em]">Revisa tu correo</p>
        <p className="text-[15px] text-texto-2">
          Te he enviado un enlace para entrar. Ábrelo <strong className="text-texto">en este mismo navegador</strong>{" "}
          y usa siempre <strong className="text-texto">el último correo</strong>: los anteriores dejan de valer.
          Una vez dentro, ponte una contraseña en Cuenta → Cambiar contraseña.
        </p>
      </div>
    );
  }

  return (
    <form action={action} className="flex flex-col gap-4">
      <label htmlFor="email-link" className={LABEL}>Correo electrónico</label>
      <input
        id="email-link" name="email" type="email" required autoComplete="email" inputMode="email"
        placeholder="tu@correo.com"
        aria-invalid={state.status === "error"}
        aria-describedby={state.status === "error" ? "link-error" : undefined}
        className={INPUT}
      />
      {state.status === "error" && (
        <p id="link-error" role="alert" className="text-sm font-medium text-texto">{state.message}</p>
      )}
      <button type="submit" disabled={pending} className={BUTTON}>{pending ? "Enviando…" : "Enviarme el enlace"}</button>
      <button type="button" onClick={onUsePassword} className={LINK_BUTTON}>Entrar con contraseña</button>
    </form>
  );
}

export function LoginForm({ hadError }: { hadError: boolean }) {
  const [mode, setMode] = useState<"password" | "link">("password");
  return mode === "password"
    ? <PasswordForm hadError={hadError} onUseLink={() => setMode("link")} />
    : <MagicLinkForm onUsePassword={() => setMode("password")} />;
}
