// Proxy (antes "middleware"): se ejecuta en el servidor ANTES de cada página.
//  1. Renueva la sesión de Supabase si ha caducado (y la guarda en cookies).
//  2. Si no hay sesión, manda a /login (o responde 401 en las rutas /api).
// La comprobación de que el usuario es la propietaria la hace la base de datos
// en cada consulta (funciones public.api_*): esto es solo la primera puerta.
import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";

import { DEMO } from "@/lib/demo-config";

// Rutas accesibles sin sesión
const PUBLIC_PATHS = ["/login", "/auth/callback"];

export async function proxy(request: NextRequest) {
  // Demo pública: sin login. Entrar, la cuenta y el retorno del correo no existen.
  if (DEMO) {
    const path = request.nextUrl.pathname;
    if (["/login", "/cuenta", "/auth"].some((p) => path.startsWith(p))) {
      return NextResponse.redirect(new URL("/", request.url));
    }
    return NextResponse.next();
  }
  let response = NextResponse.next({ request });

  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!,
    {
      cookies: {
        getAll() {
          return request.cookies.getAll();
        },
        setAll(cookiesToSet) {
          cookiesToSet.forEach(({ name, value }) => request.cookies.set(name, value));
          response = NextResponse.next({ request });
          cookiesToSet.forEach(({ name, value, options }) => response.cookies.set(name, value, options));
        },
      },
    },
  );

  // getClaims() verifica la firma del token (no se fía solo de la cookie).
  const { data } = await supabase.auth.getClaims();
  const isLoggedIn = Boolean(data?.claims?.sub);
  const path = request.nextUrl.pathname;

  if (!isLoggedIn && !PUBLIC_PATHS.some((p) => path.startsWith(p))) {
    if (path.startsWith("/api/")) {
      return NextResponse.json({ error: "No autorizado" }, { status: 401 });
    }
    const url = request.nextUrl.clone();
    url.pathname = "/login";
    url.search = "";
    return NextResponse.redirect(url);
  }
  if (isLoggedIn && path === "/login") {
    return NextResponse.redirect(new URL("/", request.url));
  }
  return response;
}

export const config = {
  // Todo menos los ficheros estáticos (y el manifest de la app instalable,
  // que el iPhone pide sin sesión)
  matcher: ["/((?!_next/static|_next/image|favicon.ico|manifest.webmanifest|.*\\.(?:svg|png|jpg|jpeg|webp|ico)$).*)"],
};
