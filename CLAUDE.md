# Sona — dashboard personal de escucha musical

Web app personal que recoge todo lo que escucho en Spotify (vía Last.fm), guarda el histórico completo, lo enriquece con metadatos e imágenes y lo muestra en un dashboard propio: estadísticas por día / semana / mes / año, comparativas, tops con portadas, reloj de escucha, obsesión del momento, descubrimientos, rachas…

El documento completo del proyecto (fuentes de datos, restricciones de APIs, modelo, funcionalidades, fases) está en `docs/proyecto.md`. Léelo antes de empezar cualquier fase. Este fichero es el resumen operativo.

## Cómo trabajar conmigo

- Soy Data Analyst: domino SQL y Python (y Power BI, que aquí NO se usa). El frontend web es terreno nuevo para mí.
- Explica las decisiones técnicas en lenguaje claro y deja el código bien comentado (comentarios en español), sobre todo en la parte web.
- Trabaja por fases (ver abajo). Antes de escribir código de una fase, propón un plan corto y espera mi OK.
- Pregunta antes de cualquier cosa difícil de deshacer (borrar datos, cambiar el esquema con datos dentro, cambiar de proveedor).
- Commits pequeños y descriptivos. No subas nunca secretos. El repositorio será público (10/12/2026): sin datos personales (correo, usuarios de Last.fm o ListenBrainz, identificadores del proyecto de Supabase); los informes `docs/informes/` se generan en local y no se suben; los commits van con la dirección anónima de GitHub. Licencia: The Unlicense.
- Cuando algo requiera que yo haga un paso manual (crear una cuenta, copiar una clave, autorizar en Spotify), dímelo con instrucciones paso a paso.
- Las decisiones de producto y diseño se toman fuera de aquí (en mi Project de Claude). Si una decisión no está en este fichero ni en `docs/proyecto.md`, pregúntame en vez de suponer.
- **04 Géneros (27/10/2026):** consultar a la propietaria antes de iniciar cualquier nuevo trabajo en esa pantalla. El OK y la publicación del rediseño de Playlists no autorizan continuar con Géneros.

## Stack (decidido)

| Capa | Herramienta |
|---|---|
| Ingesta y enriquecimiento | Python: ingesta en Vercel disparada por Supabase Cron cada 15 min; enriquecimiento separado en GitHub Actions cada 4 h |
| Base de datos | Supabase (Postgres, plan Free) |
| Lógica de métricas | Vistas SQL / vistas materializadas en Postgres (la web solo pinta) |
| Web | Next.js (App Router) + TypeScript + Tailwind CSS + shadcn/ui |
| Gráficos | Sin librería de gráficos (decisión 25/10): barras, reloj radial, mapas de calor y calendario en SVG/HTML dibujados en el servidor, cada uno con `aria-label` descriptivo, texto emergente por barra/celda y tabla oculta con los valores para lectores de pantalla. El río de géneros (Fase 5), igual, usando `d3-shape` solo para calcular las curvas. ECharts no se usa mientras no haga falta; Framer Motion, solo si se necesitan transiciones |
| Hosting | Vercel (plan Hobby) |
| Acceso | Supabase Auth, solo mi email: correo + contraseña (enlace por correo como alternativa); RLS activado en todas las tablas. Instalable en el iPhone (manifest, modo standalone) |
| "Ahora suena" | Desde el 09/12/2026, Spotify `currently-playing`: la web llama a `api_now_playing()`, que pide al servicio de ingesta (pg_net, como las playlists) la canción como mucho una vez por minuto; máximo 150 consultas al día. Sin nada sonando, la última escucha |

Todo debe caber en capas gratuitas. Si algo implica coste, avísame antes.

**Sincronización (26/10/2026):** configuración y recuperación en
`docs/sincronizacion.md`. La web comprueba el estado cada minuto mientras está
visible, refresca las métricas cuando cambian y avisa tras 30 min sin sincronizar.
El endpoint de ingesta está en un segundo proyecto Vercel (`sona-ingest`, raíz
`ingest`); la web sigue en `sona` (raíz `web`). Secretos del endpoint:
`SUPABASE_DB_URL`, `CRON_SECRET` (y `LASTFM_API_KEY`, `LASTFM_USER`, sin uso desde el
02/12/2026). Las claves de Spotify las lee del Vault.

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

- **Escuchas nuevas = ListenBrainz (09/12/2026).** Desde el 01/12/2026 la API de Last.fm exige Pro al dueño de la clave (error 33). ListenBrainz (usuario en `ingest_state.listen_source.user`) importa mis scrobbles de Last.fm con su propia clave y Sona los lee de su API pública cada 15 min (`listenbrainz.py`, `ingest_state.listen_source`): mismas horas y nombres que Last.fm. El histórico hasta el 01/12/2026 10:54 UTC es de la API de Last.fm; después, de ListenBrainz (sustituyó a las escuchas que entraron desde Spotify del 02 al 09/12; copia en `data/copias/`). Spotify (`recently-played`) queda de reserva: captura y empareja sin añadir, y la web avisa si ve ≥ 3 escuchas que ListenBrainz no trae en 24 h (11/12/2026: ListenBrainz importa de Last.fm por tandas, con 2-6 h de retraso normal y hasta 15 h de noche). Sin cambio automático de fuente: si ListenBrainz deja de funcionar, se decide otra opción. Vigilancia: `python -m sona_ingest report-listens`. Detalle: `docs/sincronizacion.md`.
- **Last.fm = fuente de las escuchas hasta el 01/12/2026** (lo que sigue describe esa etapa). Llevo años scrobbleando desde Spotify. `user.getRecentTracks` (200 por página, filtros `from`/`to` en UTC) sirve para el backfill completo y la carga incremental. Respetar el rate limit (pausas entre páginas, reintentos con backoff). Tags (`artist.getTopTags`, `track.getTopTags`) para géneros; `*.getInfo` para oyentes globales y portadas de álbum.
- **Spotify Web API = enriquecimiento** (IDs, imágenes de artista, portadas, fecha de lanzamiento, duración, géneros). App en Development Mode desde 2026:
  - Sin endpoints batch: cada pista / artista / álbum se pide uno a uno → caché en base de datos y nunca volver a pedir lo que ya tenemos.
  - Sin `popularity`, `followers` ni `label`. Search devuelve máximo 10 resultados.
  - Sin audio features, recommendations ni related artists.
  - Usar el flujo Authorization Code con refresh token de mi usuario (no client credentials). Redirect URI de loopback (`http://127.0.0.1:<puerto>/callback`).
  - **El refresh token caduca a los 6 meses de autorizar** (regla de Spotify desde julio de 2026; refrescarlo no lo alarga). Si Spotify devuelve uno nuevo, se guarda en `spotify_token`. Avisos y pasos para reautorizar: `docs/spotify-autorizacion.md`.
  - Playlists (Fase 6): `POST /me/playlists` y `/playlists/{id}/items` (las rutas `/users/{id}/playlists` y `/tracks` ya no existen). Permisos `playlist-modify-private`, `playlist-read-private` y (31/10) `playlist-modify-public`: Sona las crea privadas, pero debe poder guardar cambios aunque la propietaria la haya hecho pública en Spotify. Se puede guardar el mes actual y volver a pulsar «Guardar cambios» para sustituir canciones y orden en la misma playlist, conservando su enlace. Tras el congelado a las 72 h se usa la selección definitiva. Nunca se crean ni actualizan solas: solo por una acción de la propietaria. **Eras (16/11/2026):** una playlist por cada era de Viaje en el tiempo, 50 canciones (orden de Tops, sin límite por artista), nombre con sus años («2017-2019»; la abierta, hasta el año en curso), nunca congelada; tipo `eras` identificado por el inicio de la era.
    **Mensuales (17/11/2026):** solo canciones con al menos 2 escuchas en el mes; si no llegan a 30, se queda con las que haya (también en los meses ya congelados).
  - Cuota compartida por cuenta: ante 429 (`QUOTA_EXCEEDED`), backoff y dejar el resto para la siguiente ejecución.
- **Spotify Extended Streaming History** (JSON exportado): opcional, fase 6, solo para skips, minutos reales y plataforma.

## Datos

- Tablas: `fact_scrobble`, `fact_stream` (opcional), `dim_track`, `dim_artist`, `dim_album`, `dim_genre`, `bridge_artist_genre`, más una cola / estado de enriquecimiento. Detalle en `docs/proyecto.md` §6.
- Timestamps en UTC en tablas; conversión a `Europe/Madrid` en vistas.
- Carga idempotente: clave única (timestamp + pista) y `ON CONFLICT DO NOTHING`; poder reejecutar sin duplicar.
- Normalizar nombres para el matching Last.fm ↔ Spotify ("feat.", "Remastered", "- Live"…) y tabla de correcciones manuales.
- Guardar URLs de imágenes, nunca las imágenes.
- Recuento de escuchas = scrobbles de Last.fm (desde el 01/12/2026, leídos a través de ListenBrainz). Minutos = duración de pista (estimación) salvo que exista `ms_played`.

## Secretos

- Local: `.env` (en `.gitignore`), con un `.env.example` sin valores.
- GitHub Actions secrets: `LASTFM_API_KEY`, `LASTFM_USER`, `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`, `SPOTIFY_REFRESH_TOKEN`, `SUPABASE_DB_URL`.
- Vercel: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` (Supabase ya la llama «publishable key», antes «anon»), `LASTFM_API_KEY`, `LASTFM_USER` (sin uso desde el 09/12/2026). La secret key (antes «service_role») nunca en el cliente. **El proyecto web no tiene claves de Spotify.**
- Vault de Supabase: URL y secreto del servicio de ingesta (`sona_sync_url`, `sona_sync_token`) y claves de la app de Spotify (`spotify_client_id`, `spotify_client_secret`) para crear playlists desde el servicio de ingesta.

## Precauciones de las capas gratuitas

- Supabase Free pausa el proyecto tras 7 días sin actividad: la ingesta periódica lo mantiene vivo. Workflow semanal de backup (`pg_dump`) como artefacto, cifrado con el secreto `BACKUP_PASSPHRASE` (el repositorio es público; sin el secreto el backup falla en vez de subir una copia sin cifrar).
- GitHub Actions privado: 2.000 min/mes. Mantener cada ejecución corta (incremental + lote limitado de enriquecimiento).
- Supabase: 500 MB. Vigilar tamaño. El mantenimiento semanal registra cada vista de `analytics` (datos, índices) y avisa si se hinchan; la compactación es **manual** y solo si las medidas lo justifican (`docs/compactacion.md`). No programar `VACUUM FULL`.

## Diseño de la web (sistema v3 · referencia: `docs/design/fuentes-v3/`, que manda sobre las fuentes antiguas)

- **Logo oficial: "Onda"** (una S de trazo redondeado con un punto). Kit completo en `docs/brand/sona-logo/`. En la web, componente inline `SonaMark` (`web/src/components/logo.tsx`): la S en `currentColor` y el punto en el acento del tema. Favicon e iconos con la convención del App Router (`app/icon.svg`, `app/favicon.ico`, `app/apple-icon.png`); los PNG 192/512 y el maskable están en `web/public/` para la PWA de la Fase 6.
- **Oscuro primero, con modo claro completo.** Sigue la preferencia del sistema; el menú de cuenta tiene un interruptor Sistema · Oscuro · Claro (se guarda en el navegador).
- **Navegación**: barra superior a todo el ancho (logo, secciones en cápsula, "Ahora suena", cuenta), con efecto cristal. En móvil: botón de menú que abre un panel lateral (foco atrapado, Escape cierra, `aria-expanded`) y reproductor flotante abajo.
- **Periodo**: rango de fechas encima del título ("Esta semana"), flechas anterior/siguiente y control segmentado Día · Semana · Mes · Año, todo en cápsula.
- **Superficies**: KPIs en tarjetas (16 px); paneles (20 px) para Obsesión, gráficos, cada columna de "Lo más escuchado" y el calendario; nº 1 con imagen grande y el resto en lista con miniatura.
- **Tokens** (oscuro / claro):
  - bg `#0B0B0D` / `#F7F7F9` · surface `#1C1C1E` / `#FFFFFF` · raised `#2C2C2E` / `#EEEEF1`
  - text `#FFFFFF` / `#151518` · text2 `#A1A1A6` / `#66666D` · divider `#38383B` / `#E3E3E7`
  - accent `#FA2D48` / `#D81F41` · texto de acento en oscuro `#FF6482` (en claro `#C41A3A`) · botones `#D81F41` con texto blanco
  - Periodo anterior en barras: `#757579` (oscuro) / `#8E8E93` (claro)
  - Heatmap secuencial: `#2C2C2E` `#5A1F2B` `#8E2336` `#C8283F` `#FA2D48` (oscuro) y `#EEEEF1` `#F6C3CC` `#EE8B9C` `#E2506A` `#B5163A` (claro)
- **Tipografía**: `-apple-system, BlinkMacSystemFont, Inter, system-ui` (Inter con next/font). Números tabulares.
- **Radios**: 16 px KPIs, 20 px paneles, 14 px imagen destacada, 8 px miniaturas, círculo para artistas; botones y selectores en cápsula.
- **Color ambiental**: el panel de Obsesión usa su portada desenfocada (blur ~60 px) con una capa encima que garantiza el contraste; la cabecera de la página, un degradado muy tenue con 1–2 tonos de esa portada (extraídos en el servidor). Los gráficos NO cambian de color: acento = periodo actual, gris = periodo anterior.
- **Cristal** solo en la barra superior, el menú móvil y el reproductor flotante. Se respetan `prefers-reduced-motion` y `prefers-reduced-transparency`.
- **Nitidez de las imágenes**: la variante servida mide al menos el doble que la imagen en CSS (≤ 150 px → ~300 px; más → ~640 px), también las de Last.fm (300x300 / 770x0, en .jpg). Lo hace `sizedImage` (`web/src/lib/images.ts`) con el ancho máximo que recibe `Artwork`.
- **Sin adornos de color en tarjetas** (26/10): nada de bordes ni franjas de color en tarjetas ni degradados de color de fondo; el color de un género va solo en su cuadradito o en el gráfico.
- **Imágenes que faltan**: artista sin foto → portada de su álbum más escuchado; si tampoco hay, fondo neutro con la inicial.
- **Accesibilidad**: contraste ≥ 4,5:1 en texto; cambios de ranking con símbolo + texto (▲ ▼ = NUEVO), nunca solo color; objetivos táctiles ≥ 44 px; `alt` en portadas; gráficos con `aria-label` descriptivo; navegación por teclado.

## Fases y estado

- [x] **Fase 0 — Preparativos** (manual, yo): cuentas y claves.
- [x] **Fase 1 — Datos**: esquema en Supabase, backfill completo de Last.fm, carga incremental programada.
- [x] **Fase 2 — Enriquecimiento**: Spotify + tags de Last.fm, con caché y cola progresiva.
- [x] **Fase 3 — Capa analítica**: vistas SQL de KPIs, tops con movimiento, reloj, comparativas.
- [x] **Fase 4 — MVP web**: login, Resumen, Tops, Reloj, Ahora suena. En producción: https://sona-one-dusky.vercel.app
- [x] **Fase 5 — Analítica avanzada**: obsesión, descubrimientos, rachas, géneros en el tiempo, viaje en el tiempo. Pantallas Obsesión, Descubrir, Viaje en el tiempo y Géneros (26/10/2026).
- [ ] **Fase 6 — Extras**: historial ampliado, informes tipo Wrapped, PWA.

Al terminar cada fase: marca la casilla, resume en `docs/proyecto.md` lo que cambió y dime qué toca hacer a mí.
