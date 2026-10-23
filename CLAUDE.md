# Sona — dashboard personal de escucha musical

Web app personal que recoge todo lo que escucho en Spotify (vía Last.fm), guarda el histórico completo, lo enriquece con metadatos e imágenes y lo muestra en un dashboard propio: estadísticas por día / semana / mes / año, comparativas, tops con portadas, reloj de escucha, obsesión del momento, descubrimientos, rachas…

El documento completo del proyecto (fuentes de datos, restricciones de APIs, modelo, funcionalidades, fases) está en `docs/proyecto.md`. Léelo antes de empezar cualquier fase. Este fichero es el resumen operativo.

## Cómo trabajar conmigo

- Soy Data Analyst: domino SQL y Python (y Power BI, que aquí NO se usa). El frontend web es terreno nuevo para mí.
- Explica las decisiones técnicas en lenguaje claro y deja el código bien comentado (comentarios en español), sobre todo en la parte web.
- Trabaja por fases (ver abajo). Antes de escribir código de una fase, propón un plan corto y espera mi OK.
- Pregunta antes de cualquier cosa difícil de deshacer (borrar datos, cambiar el esquema con datos dentro, cambiar de proveedor).
- Commits pequeños y descriptivos. No subas nunca secretos.
- Cuando algo requiera que yo haga un paso manual (crear una cuenta, copiar una clave, autorizar en Spotify), dímelo con instrucciones paso a paso.
- Las decisiones de producto y diseño se toman fuera de aquí (en mi Project de Claude). Si una decisión no está en este fichero ni en `docs/proyecto.md`, pregúntame en vez de suponer.

## Stack (decidido)

| Capa | Herramienta |
|---|---|
| Ingesta y enriquecimiento | Python 3.12 en GitHub Actions (repo privado, cron cada 30–60 min) |
| Base de datos | Supabase (Postgres, plan Free) |
| Lógica de métricas | Vistas SQL / vistas materializadas en Postgres (la web solo pinta) |
| Web | Next.js (App Router) + TypeScript + Tailwind CSS + shadcn/ui |
| Gráficos | Apache ECharts (+ Framer Motion para transiciones) |
| Hosting | Vercel (plan Hobby) |
| Acceso | Supabase Auth con magic link, solo mi email; RLS activado en todas las tablas |
| "Ahora suena" | Ruta de la web que consulta Last.fm `user.getRecentTracks` (nowplaying) en vivo |

Todo debe caber en capas gratuitas. Si algo implica coste, avísame antes.

## Estructura del repo (propuesta)

```
sona/
├── CLAUDE.md
├── docs/
│   ├── proyecto.md          # documento completo del proyecto
│   └── design/              # capturas del mockup de referencia
├── ingest/                  # Python: clientes Last.fm y Spotify, carga, enriquecimiento
│   ├── sona_ingest/
│   ├── tests/
│   └── pyproject.toml
├── supabase/
│   └── migrations/          # SQL numerado: tablas, índices, vistas, RLS
├── web/                     # Next.js
└── .github/workflows/       # ingest.yml (cron), backup.yml (dump semanal)
```

## Fuentes de datos: lo imprescindible

- **Last.fm = fuente de verdad de las escuchas.** Llevo años scrobbleando desde Spotify. `user.getRecentTracks` (200 por página, filtros `from`/`to` en UTC) sirve para el backfill completo y la carga incremental. Respetar el rate limit (pausas entre páginas, reintentos con backoff). Tags (`artist.getTopTags`, `track.getTopTags`) para géneros; `*.getInfo` para oyentes globales y portadas de álbum.
- **Spotify Web API = enriquecimiento** (IDs, imágenes de artista, portadas, fecha de lanzamiento, duración, géneros). App en Development Mode desde 2026:
  - Sin endpoints batch: cada pista / artista / álbum se pide uno a uno → caché en base de datos y nunca volver a pedir lo que ya tenemos.
  - Sin `popularity`, `followers` ni `label`. Search devuelve máximo 10 resultados.
  - Sin audio features, recommendations ni related artists.
  - Usar el flujo Authorization Code con refresh token de mi usuario (no client credentials). Redirect URI de loopback (`http://127.0.0.1:<puerto>/callback`).
  - Cuota compartida por cuenta: ante 429 (`QUOTA_EXCEEDED`), backoff y dejar el resto para la siguiente ejecución.
- **Spotify Extended Streaming History** (JSON exportado): opcional, fase 6, solo para skips, minutos reales y plataforma.

## Datos

- Tablas: `fact_scrobble`, `fact_stream` (opcional), `dim_track`, `dim_artist`, `dim_album`, `dim_genre`, `bridge_artist_genre`, más una cola / estado de enriquecimiento. Detalle en `docs/proyecto.md` §6.
- Timestamps en UTC en tablas; conversión a `Europe/Madrid` en vistas.
- Carga idempotente: clave única (timestamp + pista) y `ON CONFLICT DO NOTHING`; poder reejecutar sin duplicar.
- Normalizar nombres para el matching Last.fm ↔ Spotify ("feat.", "Remastered", "- Live"…) y tabla de correcciones manuales.
- Guardar URLs de imágenes, nunca las imágenes.
- Recuento de escuchas = scrobbles de Last.fm. Minutos = duración de pista (estimación) salvo que exista `ms_played`.

## Secretos

- Local: `.env` (en `.gitignore`), con un `.env.example` sin valores.
- GitHub Actions secrets: `LASTFM_API_KEY`, `LASTFM_USER`, `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`, `SPOTIFY_REFRESH_TOKEN`, `SUPABASE_DB_URL`.
- Vercel: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` (Supabase ya la llama «publishable key», antes «anon»), `LASTFM_API_KEY`, `LASTFM_USER`. La secret key (antes «service_role») nunca en el cliente.

## Precauciones de las capas gratuitas

- Supabase Free pausa el proyecto tras 7 días sin actividad: la ingesta periódica lo mantiene vivo. Workflow semanal de backup (`pg_dump`) como artefacto.
- GitHub Actions privado: 2.000 min/mes. Mantener cada ejecución corta (incremental + lote limitado de enriquecimiento).
- Supabase: 500 MB. Vigilar tamaño.

## Diseño de la web (referencia: capturas en `docs/design/`)

- Claro, suave y con carácter. **Sin panel lateral.**
- **Navegación "tracklist"**: barra horizontal centrada bajo la cabecera, secciones numeradas como pistas de un disco: 01 Resumen · 02 Tops · 03 Reloj · 04 Géneros · 05 Obsesión · 06 Descubrir · 07 Viaje en el tiempo. Activa en negrita con subrayado de acento (3 px). En móvil: chips deslizables y píldora flotante de "Ahora suena" abajo.
- **Periodo como titular**: etiqueta de rango en versalitas + título enorme ("Esta semana"), flechas anterior/siguiente y control segmentado Día · Semana · Mes · Año (activo en tinta con texto blanco).
- **Superficies variadas**: KPIs sin tarjeta, sobre el fondo, con filete superior de 2 px y cifra grande; paneles oscuros para "Obsesión" y el reloj radial; tarjetas blancas (radio 28 px) solo para gráficos; tops con el nº 1 en imagen grande y el resto en lista con miniatura.
- **Tokens**:
  - Fondo `#ECEAF4` (lavanda) · tinta `#1F1B2E` · texto secundario `#5D5870` · panel oscuro `#231E35` · texto sobre oscuro `#C9C4DA`
  - Acento `#7486DC` · acento fuerte / texto de acento `#3E4AAE` / `#4146A8` · melocotón `#F2B497` (obsesión, "NUEVO", hora punta)
  - Escala secuencial (heatmaps): `#ECEAF2` `#D2D6F3` `#A9B1EA` `#7C89DD` `#3E4AAE`
  - Radios: 28 px paneles, 22 px imágenes destacadas, 8 px miniaturas de álbum, círculo para artistas
- **Tipografía**: titulares y cifras en Bricolage Grotesque (600 títulos, 500 cifras, tracking negativo); texto en DM Sans; números tabulares.
- **Accesibilidad**: contraste ≥ 4,5:1 en texto; cambios de ranking con símbolo + texto (▲ ▼ = NUEVO), nunca solo color; objetivos táctiles ≥ 44 px; `alt` en portadas; gráficos con `aria-label` descriptivo; navegación por teclado; modo oscuro más adelante.

## Fases y estado

- [x] **Fase 0 — Preparativos** (manual, yo): cuentas y claves.
- [x] **Fase 1 — Datos**: esquema en Supabase, backfill completo de Last.fm, carga incremental programada.
- [x] **Fase 2 — Enriquecimiento**: Spotify + tags de Last.fm, con caché y cola progresiva.
- [x] **Fase 3 — Capa analítica**: vistas SQL de KPIs, tops con movimiento, reloj, comparativas.
- [ ] **Fase 4 — MVP web**: login, Resumen, Tops, Reloj, Ahora suena.
- [ ] **Fase 5 — Analítica avanzada**: obsesión, descubrimientos, rachas, géneros en el tiempo, viaje en el tiempo.
- [ ] **Fase 6 — Extras**: historial ampliado, informes tipo Wrapped, PWA.

Al terminar cada fase: marca la casilla, resume en `docs/proyecto.md` lo que cambió y dime qué toca hacer a mí.
