"use client";
// Formulario de acceso. Por defecto, correo y contraseña. Como alternativa
// (contraseña olvidada, o aún sin contraseña), un correo con un código de 6
// dígitos que se escribe aquí mismo; el mismo correo trae también el enlace de
// antes. El código es lo que funciona en la app instalada del iPhone: no
// comparte sesión con Safari, que es donde se abriría el enlace.
// Es un componente de cliente solo para mostrar el estado (enviando /
// enviado / error); el envío lo resuelven las acciones del servidor.

import { useActionState, useState } from "react";

import { sendMagicLink, signInWithPassword, verifyCode, type LoginState } from "./actions";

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
        ¿Sin contraseña? Te envío un código por correo
      </button>
    </form>
  );
}

/** Paso 2: escribir el código que ha llegado por correo. */
function CodeForm({ email, onRestart }: { email: string; onRestart: () => void }) {
  const [state, action, pending] = useActionState(verifyCode, { status: "sent", email } as LoginState);
  return (
    <form action={action} className="flex flex-col gap-4">
      <div role="status" className="flex flex-col gap-2">
        <p className="text-2xl font-bold tracking-[-0.03em]">Revisa tu correo</p>
        <p className="text-[15px] text-texto-2">
          Te he enviado un código de 6 dígitos a <strong className="text-texto">{email}</strong>. Usa siempre el del
          último correo.
        </p>
      </div>
      <input type="hidden" name="email" value={email} />
      <label htmlFor="code" className={LABEL}>Código</label>
      <input
        id="code" name="code" type="text" required inputMode="numeric" autoComplete="one-time-code"
        pattern="[0-9 ]{6,12}" maxLength={12} placeholder="123456"
        aria-invalid={Boolean(state.message)}
        aria-describedby={state.message ? "code-error" : "code-help"}
        className={`${INPUT} text-center text-2xl font-semibold tracking-[0.3em]`}
      />
      {state.message ? (
        <p id="code-error" role="alert" className="text-sm font-medium text-texto">{state.message}</p>
      ) : (
        <p id="code-help" className="-mt-2 text-[13px] text-texto-2">
          El correo trae también un enlace: sirve si lo abres en este mismo navegador (no desde la app instalada).
        </p>
      )}
      <button type="submit" disabled={pending} className={BUTTON}>{pending ? "Entrando…" : "Entrar"}</button>
      <button type="button" onClick={onRestart} className={LINK_BUTTON}>Pedir otro código</button>
    </form>
  );
}

/** Paso 1: pedir el correo con el código (y el enlace). */
function MagicLinkForm({ onUsePassword, onRestart }: { onUsePassword: () => void; onRestart: () => void }) {
  const [state, action, pending] = useActionState(sendMagicLink, initial);

  if (state.status === "sent" && state.email) {
    return <CodeForm email={state.email} onRestart={onRestart} />;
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
      <button type="submit" disabled={pending} className={BUTTON}>{pending ? "Enviando…" : "Enviarme un código"}</button>
      <button type="button" onClick={onUsePassword} className={LINK_BUTTON}>Entrar con contraseña</button>
    </form>
  );
}

export function LoginForm({ hadError }: { hadError: boolean }) {
  const [mode, setMode] = useState<"password" | "link">("password");
  const [round, setRound] = useState(0);   // «Pedir otro código»: el formulario vuelve a empezar
  return mode === "password"
    ? <PasswordForm hadError={hadError} onUseLink={() => setMode("link")} />
    : <MagicLinkForm key={round} onUsePassword={() => setMode("password")} onRestart={() => setRound((n) => n + 1)} />;
}
