<p align="center">
  <img src="docs/brand/sona-logo/sona-icon.svg" alt="" width="64" height="64">
</p>

<h1 align="center">Sona</h1>

<p align="center">
  Un dashboard personal de escucha: todas las canciones que he puesto desde 2017, guardadas, enriquecidas y convertidas en mi propio <i>Wrapped</i>, cualquier día del año.
</p>

<p align="center">
  <a href="https://sona-uigs.vercel.app"><b>Demo en vivo</b></a> ·
  <a href="README.md">Read in English</a>
</p>

<p align="center">
  <a href="https://sona-uigs.vercel.app"><img src="docs/media/resumen-2025.png" alt="Pantalla Resumen de 2025: indicadores de escucha comparados con 2024, la canción del año con su portada y su minigráfica por meses, y las escuchas por mes de 2025 frente a 2024"></a>
</p>

## Qué es

Spotify solo te cuenta lo que has escuchado una vez al año. **Sona** guarda el historial completo (**más de 110.000 escuchas desde julio de 2017**), lo enriquece con portadas, géneros y fechas de lanzamiento y lo muestra en un dashboard hecho a mi medida:

- **Resumen**: escuchas, minutos, artistas y descubrimientos de cualquier día, semana, mes o año, siempre comparados de forma justa con el periodo anterior *en el mismo punto*; canción del mes o del año, u obsesión de la semana; calendario de escucha.
- **Tops**: artistas, álbumes y canciones con su movimiento (▲ ▼ = NUEVO) frente al periodo anterior, hasta el puesto 50.
- **Reloj**: reloj radial y mapa de calor hora × día de los últimos 90 días.
- **Géneros**: mezcla de géneros, microgéneros, géneros según el momento del día y un «río» de géneros a lo largo de los años.
- **Obsesión**: la canción, el artista o el álbum que tengo en bucle, frente a mi «obsesión típica», con historial y récords.
- **Descubrir**: artistas nuevos, cuáles se quedaron, a quién echo de menos y joyas ocultas.
- **Viaje en el tiempo**: tal día como hoy en años anteriores, mis eras musicales, fichas de cada año e hitos.
- **Playlists**: playlists mensuales y de cada era que se guardan en Spotify, solo cuando pulso el botón.
- **Ahora suena** en la barra superior.

La web real es privada (solo entro yo). La **[demo](https://sona-uigs.vercel.app)** es la misma web con mis datos reales congelados el 31/12/2025, navegable desde 2023, de solo lectura y sin login.

<p align="center">
  <img src="docs/media/resumen-tops.png" alt="Artistas, álbumes y canciones más escuchados de 2025 con portadas y movimiento en el ranking, y el calendario de escucha del año" width="49%">
  <img src="docs/media/movil-mes.jpeg" alt="Vista móvil de octubre de 2025: indicadores, canción del mes y escuchas por día" width="24%">
  <img src="docs/media/movil-tops.jpeg" alt="Vista móvil de los artistas más escuchados del mes" width="24%">
</p>

## Arquitectura

```mermaid
flowchart LR
    LFM["Last.fm<br/>(scrobbles desde Spotify)"] --> LB["API de ListenBrainz"]
    CRON["Supabase Cron + pg_net<br/>cada 15 min"] --> ING
    LB --> ING["Servicio de ingesta<br/>Python en Vercel"]
    ING <--> SP["Spotify Web API"]
    ING --> DB[("Supabase Postgres<br/>hechos · dimensiones<br/>vistas materializadas")]
    GHA["GitHub Actions<br/>enriquecimiento cada 4 h<br/>backup semanal"] --> DB
    GHA <--> SP
    DB -- "funciones api_* solo para la propietaria" --> WEB["Web en Next.js<br/>Vercel"]
    WEB -- "ahora suena · guardar playlist<br/>(vía pg_net)" --> DB
```

- **Ingesta** cada 15 minutos: Supabase Cron llama a un endpoint de Python en Vercel, que lee las escuchas nuevas y las carga de forma idempotente (clave única por hora + pista, `ON CONFLICT DO NOTHING`).
- **Enriquecimiento** cada 4 horas en GitHub Actions: IDs de Spotify, fotos de artistas, portadas, fechas de lanzamiento, duraciones y tags de Last.fm para los géneros, con caché en la base para no pedir nunca dos veces lo mismo.
- **Toda la lógica de métricas está en SQL**: un modelo en estrella (`fact_scrobble`, `dim_track`, `dim_artist`, `dim_album`, géneros) alimenta 21 vistas materializadas que se refrescan tras cada carga, y 41 funciones `api_*` devuelven justo lo que necesita cada pantalla. La web solo pinta.
- **La web no tiene claves de Spotify.** Cuando necesita Spotify («Ahora suena», guardar una playlist) se lo pide a la base, que llama al servicio de ingesta con `pg_net` y un secreto guardado en Supabase Vault.

## Tecnologías

| Capa | Herramientas |
|---|---|
| Datos y métricas | PostgreSQL en Supabase: vistas materializadas, funciones de ventana, RLS, Vault, Cron, pg_net |
| Ingesta y enriquecimiento | Python 3.12 (`requests`, `psycopg`), Vercel Functions, GitHub Actions |
| Web | Next.js 16 (App Router, Server Components, Cache Components), React 19, TypeScript, Tailwind CSS 4 |
| Gráficos | Sin librería de gráficos: SVG/HTML dibujado en el servidor (`d3-shape` solo para las curvas del río de géneros) |
| Acceso y hosting | Supabase Auth (solo la propietaria), Vercel; instalable en el iPhone (PWA) |
| Tests | pytest (unitarios + integración contra un Postgres desechable en CI), Vitest |

Todo funciona en capas gratuitas: **0 € al mes**.

## Retos y decisiones

- **APIs gratuitas que cambian.** El Development Mode de Spotify no tiene endpoints por lotes ni popularidad, y su autorización caduca a los 6 meses, así que Sona guarda en caché cada consulta y reparte un presupuesto diario de peticiones entre el enriquecimiento, las playlists y «Ahora suena». En diciembre de 2026 Last.fm empezó a exigir suscripción de pago para leer su API: desde entonces las escuchas nuevas llegan por **ListenBrainz** (que importa los mismos scrobbles), y el historial reciente de Spotify sirve de comprobación y avisa si faltan escuchas.
- **Comparativas justas.** «Esta semana frente a la anterior» compara hasta el mismo día y la misma hora; los meses usan aritmética de calendario (31 de marzo − 1 mes = 28 de febrero); los días de cambio de hora tienen 23 o 25 horas; las horas se guardan en UTC y se convierten a Europe/Madrid en las vistas. Cada caso tiene su test.
- **Rapidez con una base gratuita.** Los cálculos pesados están precalculados en vistas materializadas, así que cada pantalla responde en unos cientos de milisegundos; cada sección carga por separado con su esqueleto.
- **500 MB de espacio.** Un proceso semanal registra el tamaño de cada vista y solo avisa si la hinchazón *sigue creciendo*; la compactación es un procedimiento manual documentado, nunca un `VACUUM FULL` automático.
- **Seguridad para una web de una sola usuaria.** RLS en todas las tablas, un único correo permitido comprobado dentro de cada función `api_*`, secretos en Vault y en GitHub/Vercel, y un repositorio público sin datos personales.
- **Gráficos accesibles sin librería.** Barras, reloj radial, mapas de calor y calendario son SVG/HTML con `aria-label` descriptivo, texto emergente en cada barra y tablas ocultas para lectores de pantalla; los cambios de ranking usan símbolo y texto, nunca solo color. Oscuro primero, con modo claro completo.
- **Una demo de una web privada.** Un workflow manual monta un Postgres desechable con el reloj en el 31/12/2025 gracias a *libfaketime*, copia solo las escuchas hasta esa fecha y guarda las respuestas de cada función `api_*` para cada día, semana, mes y año desde 2023 (unas 13.300 respuestas, 7,4 MB comprimidos). La demo lee esa foto en lugar de una base de datos. Detalle en [`docs/demo.md`](docs/demo.md).

## Cómo lo hice

Soy analista de datos en consultoría (SQL, Python, Power BI) y me estoy formando en data engineering. Sona es mi forma de practicarlo de punta a punta, con datos que me importan: pipelines de ingesta programados, un modelo en estrella, una capa analítica en SQL, monitorización y copias de seguridad, y una web, que era terreno nuevo para mí.

Lo construí entre octubre y diciembre de 2026 trabajando con agentes de IA (Claude Code) como compañero de programación:

1. **Yo decido; el agente propone y ejecuta.** El producto, la definición de cada métrica («¿qué cuenta como descubrimiento?») y el diseño son decisiones mías, escritas en [`CLAUDE.md`](CLAUDE.md) y [`docs/proyecto.md`](docs/proyecto.md), que hacen de memoria del proyecto. Antes de cada fase o cambio, un plan corto; el código, solo con mi OK.
2. **Primero, SQL.** Cada métrica fue primero una consulta que validé contra los rankings de Last.fm, luego una vista y luego una pantalla.
3. **Nada se publica sin comprobarlo.** Tests unitarios, tests de integración contra un Postgres desechable en CI y una revisión de cada pantalla en el navegador antes de publicar cada cambio.

## Estructura

```
ingest/              Python: ingesta, enriquecimiento, mantenimiento, foto de la demo
supabase/migrations/ SQL: esquema, vistas, funciones api_*, RLS (numerado)
web/                 Web en Next.js (y web/demo-data, la foto de la demo)
docs/                Documentación del proyecto, sistema de diseño y capturas
.github/workflows/   Tests, enriquecimiento, backup semanal, foto de la demo
```

## Montar el tuyo

Sona está pensada para una sola persona, pero puedes montarla con tus propias cuentas (Last.fm o ListenBrainz, una app de desarrollador de Spotify, un proyecto gratuito de Supabase y Vercel): aplica `supabase/migrations`, rellena `.env` a partir de `.env.example`, carga tu historial con `python -m sona_ingest backfill` y despliega `web` e `ingest` como dos proyectos de Vercel. Los pasos detallados están en [`docs/`](docs), empezando por [`docs/sincronizacion.md`](docs/sincronizacion.md).

## Licencia

[The Unlicense](LICENSE): dominio público. Coge lo que te sirva.
