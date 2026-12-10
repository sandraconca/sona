// GET /api/now-playing → { nowPlaying, track, artist, … } para el cliente.
// El proxy ya rechaza peticiones sin sesión (401); aquí se vuelve a comprobar
// cerca del dato, como recomienda Next.js.
import { NextResponse } from "next/server";

import { getNowPlaying } from "@/lib/now-playing";
import { DEMO } from "@/lib/demo-config";
import { createClient } from "@/lib/supabase/server";

export async function GET() {
  if (DEMO) return NextResponse.json(await getNowPlaying()); // demo: sin sesión
  const supabase = await createClient();
  const { data } = await supabase.auth.getClaims();
  if (!data?.claims?.sub) {
    return NextResponse.json({ error: "No autorizado" }, { status: 401 });
  }
  const now = await getNowPlaying();
  return NextResponse.json(now, {
    // Solo para este navegador y sin guardarla: el cliente pregunta cada 30 s.
    headers: { "Cache-Control": "private, no-store" },
  });
}
