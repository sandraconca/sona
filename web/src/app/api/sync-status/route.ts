// Lectura ligera y sin caché. La RPC comprueba la propietaria, además de la
// sesión: estar autenticado no permite leer el estado de otra persona.
import { NextResponse } from "next/server";

import { createClient } from "@/lib/supabase/server";

const headers = { "Cache-Control": "private, no-store" };

export async function GET() {
  const supabase = await createClient();
  const { data: claims } = await supabase.auth.getClaims();
  if (!claims?.claims?.sub) {
    return NextResponse.json({ error: "No autorizado" }, { status: 401, headers });
  }
  const { data, error } = await supabase.rpc("api_updated_at");
  if (error) {
    const status = error.code === "42501" ? 403 : 503;
    return NextResponse.json({ error: "No se ha podido comprobar la actualización" }, { status, headers });
  }
  return NextResponse.json(data, { headers });
}
