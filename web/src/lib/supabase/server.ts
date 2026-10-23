// Cliente de Supabase para el SERVIDOR (Server Components, Server Actions y
// Route Handlers). Lee y escribe la sesión en las cookies de la petición.
// Nunca se importa desde el navegador: "server-only" lo garantiza en el build.
import "server-only";

import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";

export async function createClient() {
  const cookieStore = await cookies();

  return createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!,
    {
      cookies: {
        getAll() {
          return cookieStore.getAll();
        },
        setAll(cookiesToSet) {
          // En un Server Component las cookies son de solo lectura: el proxy
          // (src/proxy.ts) ya se encarga de renovar la sesión, así que aquí
          // se puede ignorar el error.
          try {
            cookiesToSet.forEach(({ name, value, options }) => cookieStore.set(name, value, options));
          } catch {
            /* lectura desde un Server Component */
          }
        },
      },
    },
  );
}
