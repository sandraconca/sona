# Sona · web

Next.js 16 (App Router, Cache Components) + TypeScript + Tailwind. Ver `CLAUDE.md` y `docs/proyecto.md`.

```bash
npm install
npm run dev        # http://localhost:3000 (necesita web/.env.local)
npm test           # tests de utilidades (Vitest)
npm run lint && npm run typecheck && npm run build
```

- Datos solo desde el servidor (`src/lib/data.ts`), a través de las funciones `public.api_*` de Supabase,
  que comprueban en la base que el usuario es la propietaria.
- Sesión con Supabase Auth (enlace mágico, flujo PKCE). `src/proxy.ts` renueva la sesión y protege las rutas.
- Región de las funciones de Vercel: `dub1` (`vercel.json`), la misma zona que Supabase (eu-west-1).
