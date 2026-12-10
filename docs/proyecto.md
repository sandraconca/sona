# Sona — Dashboard personal de escucha musical (Spotify + Last.fm)

> Borrador v0.3 — 20/10/2026. Documento vivo: lo iremos ajustando según tomemos decisiones.

## 1. Objetivo

Construir un sistema personal que capture en (casi) tiempo real todo lo que escucho en Spotify, guarde el histórico completo, lo enriquezca con metadatos (artistas, álbumes, canciones, géneros, portadas e imágenes) y lo explote en una **web app propia**, moderna, fluida y accesible, con:

- Estadísticas de escucha por día, semana, mes y año.
- Comparativas entre periodos (esta semana vs. la anterior, mes vs. mes, año vs. año).
- Visiones interactivas de hábitos: a qué hora escucho más, qué géneros según el momento, cuál es mi obsesión del momento, descubrimientos, rachas…
- Una experiencia visual cuidada, con portadas e imágenes de artistas en todas las vistas.

Inspiración: Last.fm (Last.week, Listening Clock, informes mensuales/anuales), stats.fm y Spotify Wrapped, pero con mis propias métricas y diseño.

## 2. Contexto y requisitos

- Soy Data Analyst (Power BI, DAX, Power Query, modelado semántico; también SQL, Python y BigQuery). Me siento cómoda en SQL y Python; el frontend web es terreno nuevo, así que el código de la web debe ser claro y bien explicado.
- Proyecto personal y no comercial; el único usuario soy yo.
- Tengo **Spotify Premium** y **Last.fm desde hace muchos años** con scrobbling activo → Last.fm ya contiene la mayor parte de mi historial.
- **No Power BI**: demasiadas limitaciones visuales. Quiero algo moderno, fluido y accesible.
- Requisitos no funcionales:
  - **Coste cero** (capas gratuitas) y stack **fácil y ligero**.
  - Mantenimiento mínimo; los datos no se pierden si un proceso falla (Last.fm guarda la fuente de verdad).
  - Accesible desde cualquier dispositivo: diseño responsive y mobile-first, instalable en el móvil (PWA), modo oscuro.
  - Accesibilidad: buen contraste, navegación por teclado, textos alternativos en portadas, gráficos que no dependan solo del color.
  - Privado: solo yo puedo entrar.

## 3. Fuentes de datos y restricciones (estado a octubre 2026)

### 3.1 Last.fm — fuente principal de escuchas
- Scrobbling nativo desde Spotify, ya conectado desde hace años.
- Regla de scrobble: pista de más de 30 s y escuchada al menos la mitad o 4 minutos.
- API pública con API key (sin login de usuario para leer):
  - `user.getRecentTracks`: histórico completo paginable (hasta 200 por página), filtros `from`/`to` en UTC, marca la canción que suena ahora (`nowplaying`). Sirve tanto para el backfill de años como para la carga incremental.
  - `user.getTopArtists / getTopAlbums / getTopTracks` por periodo (útil para validar cifras).
  - `artist.getTopTags` / `track.getTopTags` → géneros a partir de tags de la comunidad (más ricos que los de Spotify).
  - `artist.getInfo` / `track.getInfo` / `album.getInfo` → oyentes y reproducciones globales (sustituto de `popularity`), duración, portadas.
- No da milisegundos escuchados ni skips. Las imágenes de artista de su API son genéricas en la práctica → usar Spotify para imágenes de artista; las portadas de álbum sí funcionan.

### 3.2 Spotify Web API — enriquecimiento y "ahora suena"
- Development Mode (desde febrero/marzo 2026): requiere que el propietario tenga Premium (si caduca, la app deja de funcionar); máximo 5 usuarios; cuota contada por cuenta de desarrollador.
- **Sin endpoints batch** (`GET /tracks`, `/artists`, `/albums`…): cada entidad se pide una a una → caché obligatoria y enriquecimiento progresivo.
- **Campos eliminados**: `popularity`, `followers` de artistas, `label` de álbumes. Search limitado a 10 resultados por llamada.
- Sin audio features, recommendations ni related artists (desde noviembre 2024).
- `recently-played` solo devuelve las últimas 50 → no se usa como histórico.
- Disponibles y útiles: búsqueda de pista (→ ID, portada, fecha de lanzamiento, duración, explicit, artistas), `GET /artists/{id}` (imagen y géneros), `currently-playing`, `me/top/*`.
- **Refresh token: caduca a los 6 meses de autorizar** (desde el 20/07/2026 para apps existentes; renovar el access token no lo alarga; al caducar, `invalid_grant` y reautorizar). Puede rotar: si llega uno nuevo se guarda en `spotify_token`. Ver `docs/spotify-autorizacion.md`.
- **Playlists** (cambios de febrero de 2026): `POST /me/playlists` (no `/users/{id}/playlists`), `POST`/`PUT /playlists/{id}/items` (no `/tracks`), hasta 100 URIs por petición; `GET /playlists/{id}/items` solo para playlists propias. Permisos: `playlist-modify-private`, `playlist-read-private` y `playlist-modify-public` (este último, desde el 31/10/2026, para guardar cambios en una playlist que la propietaria haya hecho pública).
- Géneros a nivel de artista, a menudo vacíos en artistas pequeños → complementar con tags de Last.fm.

### 3.3 Spotify Extended Streaming History — complemento opcional
- Se solicita en Privacidad → Descargar tus datos → historial ampliado (tarda hasta 30 días).
- Aporta lo que Last.fm no tiene: `ms_played`, `skipped`, `shuffle`, `platform`, `reason_start`, `reason_end`, y también las reproducciones que no llegaron a scrobble.
- Como Last.fm ya cubre años de historia, se usa solo para analítica extra (skips, minutos reales, plataforma), no para el recuento principal.

## 4. Stack tecnológico (decidido)

Criterio: gratis, ligero, pocas piezas, y que el análisis se haga en SQL (mi terreno).

| Capa | Herramienta | Por qué |
|---|---|---|
| Ingesta y enriquecimiento | **Python** en **Vercel**, cada 15 min desde **Supabase Cron**; enriquecimiento aparte en **GitHub Actions**, cada 4 h | Reutiliza la ingesta existente y evita los retrasos de Actions para las escuchas |
| Base de datos | **Supabase** (Postgres gestionado, plan Free) | SQL estándar; 500 MB de base de datos, sobrado para cientos de miles de escuchas; API y autenticación incluidas |
| Capa analítica | **Vistas SQL / vistas materializadas** en Postgres | La lógica de métricas vive en SQL; la web solo pinta |
| Web app | **Next.js + TypeScript + Tailwind CSS + shadcn/ui** | Estándar moderno, rápido, responsive, buen soporte de accesibilidad |
| Gráficos | **SVG/HTML dibujado en el servidor**, sin librería (decisión 25/10; `d3-shape` solo para calcular curvas) | Barras, calendario, mapa de calor hora × día, reloj radial y río de géneros, con `aria-label` y tabla accesible de valores. Más ligero que una librería y se ve antes. ECharts, solo si algún gráfico lo necesita |
| Hosting web | **Vercel** (plan Hobby, uso personal no comercial) | Despliegue automático desde GitHub, gratis |
| Acceso privado | **Supabase Auth** (login solo para mi email) | Sin coste y sin contraseñas que gestionar (magic link) |
| "Ahora suena" | Ruta de la web que consulta `user.getRecentTracks` (nowplaying) en el momento | Tiempo real sin depender del cron |

Descartados: Power BI (limitaciones visuales), Streamlit (rápido de hacer pero poco fluido y menos personalizable), BigQuery (más pesado de lo necesario para este volumen).

Precauciones de las capas gratuitas:
- Supabase Free pausa los proyectos tras 7 días sin actividad → la ingesta periódica lo mantiene activo; aun así, hacer copia de seguridad periódica (dump a fichero).
- GitHub Actions en repo privado: 2.000 min/mes. Sus cron han dejado huecos de varias horas: desde el 26/10 las escuchas se programan en Supabase y Actions queda para enriquecimiento y respaldo. Vigilar también el consumo de funciones en Vercel.
- Vigilar el límite de 500 MB si se carga el historial ampliado completo.

## 5. Arquitectura

**Actualización del 26/10/2026:** el reloj de la ingesta pasa a Supabase Cron
(cada 15 min), que llama al endpoint Python privado de `sona-ingest` en Vercel.
GitHub conserva enriquecimiento y respaldo. La web comprueba una marca de versión
y refresca sus métricas sin perder filtros. Detalle operativo, límites y reversión:
[Sincronización](sincronizacion.md). El diagrama siguiente refleja la arquitectura inicial.

```
[Spotify] ──scrobble──> [Last.fm] ──user.getRecentTracks──> [GitHub Actions: Python, cada 30–60 min]
                            │                                         │
                            │                                         ├─> enriquecimiento (Spotify API + Last.fm tags, con caché)
                            │                                         ▼
[Extended Streaming History JSON] ──carga única (opcional)──> [Supabase Postgres: tablas + vistas analíticas]
                            │                                         │
                            └──── nowplaying (en vivo) ───> [Web app Next.js en Vercel] <──┘
```

1. **Backfill**: carga única de todo el historial de Last.fm (paginando `user.getRecentTracks` de 200 en 200, respetando el rate limit).
2. **Carga incremental**: cada ejecución pide solo lo posterior al último `played_at` guardado. Idempotente (clave única por timestamp + pista) para poder reejecutar sin duplicar.
3. **Enriquecimiento progresivo**: entidades nuevas a una cola; en cada ejecución se enriquece un lote, empezando por lo más escuchado. Backoff ante errores 429 de cuota. Las URLs de imágenes se guardan (no las imágenes).
4. **Vistas analíticas**: se refrescan al terminar cada ingesta.
5. **Web**: lee las vistas; "ahora suena" va en vivo contra Last.fm.

## 6. Modelo de datos

- `fact_scrobble` (fuente: Last.fm): `scrobble_id`, `played_at_utc`, `track_key`, `artist_key`, `album_key`, `loaded_at`.
- `fact_stream` (fuente: historial ampliado, opcional): `played_at_utc`, `track_key`, `ms_played`, `skipped`, `shuffle`, `platform`, `reason_start`, `reason_end`.
- `dim_track`: `track_key`, `name`, `spotify_track_id`, `lastfm_mbid`, `duration_ms`, `explicit`, `enrichment_status`.
- `dim_artist`: `artist_key`, `name`, `spotify_artist_id`, `image_url`, `lastfm_listeners`, `enrichment_status`.
- `dim_album`: `album_key`, `name`, `spotify_album_id`, `release_date`, `cover_url`, `total_tracks`.
- `dim_genre` + `bridge_artist_genre` (muchos a muchos; origen Spotify o Last.fm, con peso del tag).
- Calendario y franjas horarias como vistas o columnas calculadas (hora local Europe/Madrid, madrugada / mañana / tarde / noche, laborable / fin de semana).

Reglas de negocio:
- Timestamps en UTC en las tablas; conversión a Europe/Madrid en las vistas.
- Recuento de escuchas = scrobbles de Last.fm (fuente de verdad).
- Minutos escuchados = duración de la pista (estimación) salvo donde exista `ms_played` del historial ampliado.
- Normalización de nombres para el matching Last.fm ↔ Spotify ("feat.", "Remastered", "- Live"…) y tabla de correcciones manuales para los casos que fallen.

Decisiones de implementación (Fase 1, 20/10/2026):
- **Dos normalizaciones por nombre.** `name_norm` = normalización segura (mayúsculas, espacios, formas Unicode, comillas y guiones tipográficos) y es la identidad de cada artista / álbum / pista. `name_match` = normalización agresiva (sin "feat.", "Remastered", "- Live", tildes ni signos), solo para buscar en Spotify. Consecuencia: "Song" y "Song - Remastered 2011" son dos pistas distintas en las tablas. **Pendiente:** decidir más adelante si se agrupan en los tops.
- **Álbumes recopilatorios partidos por artista.** Last.fm no da el artista del álbum, solo el de la pista; un álbum se identifica por (artista de la pista, nombre), así que un recopilatorio con varios artistas aparece como varios álbumes. **Revisar en la Fase 2** (Spotify sí da el artista del álbum).
- **Portadas desde la Fase 1:** `cover_url` se rellena con la imagen que trae cada scrobble de Last.fm (descartando la imagen de relleno). La Fase 2 la completará con Spotify.
- **Conexión:** siempre por el **Session pooler** de Supabase (puerto 5432). La carga usa tablas temporales y bloqueos de sesión, que no funcionan con el Transaction pooler (6543); el código se niega a arrancar con ese puerto.
- **Migraciones** con `python -m sona_ingest migrate` (aplica los `.sql` pendientes de `supabase/migrations` y los apunta en `schema_migrations`). No se aplican solas desde GitHub Actions.
- **Backfill** por meses naturales (UTC), del más antiguo al más reciente, con punto de control en `ingest_state` guardado en la misma transacción que los datos; reanudable. Se ejecuta en local, no en Actions. Al terminar lanza un incremental y compara el total con el `playcount` de `user.getInfo`.
- **Incremental** cada hora (minuto 17) desde el último scrobble guardado menos 48 h, para recoger scrobbles que llegan tarde. No hace nada mientras el backfill no esté completo.
- **Backup** semanal (domingos) con `pg_dump` del esquema `public`, guardado como artefacto 28 días.

Decisiones de implementación (Fase 2, 21/10/2026):
- **Cola de enriquecimiento** (`enrichment_task`): una tarea por entidad y fuente (pista × Spotify, artista × Spotify, artista × Last.fm). `done` = en caché, nunca se vuelve a pedir. La prioridad se calcula al vuelo por nº de escuchas: primero las pistas con **2 o más escuchas**, la cola larga (1 escucha) después. Los errores se reintentan con espera creciente (máx. 5 intentos).
- **Cuota de búsqueda de Spotify** (medida el 22/10/2026): **~700 búsquedas por ventana de 24 h**, contada desde la primera búsqueda; la nº 701 recibió `429 QUOTA_EXCEEDED` con `Retry-After` = fin de la ventana. `GET /artists/{id}` tiene cuota aparte. **Presupuesto compartido** (cron + tandas manuales) en `ingest_state.spotify_busquedas`: 690 por ventana, descontadas de forma atómica; 69 (10 %) reservadas a pistas escuchadas en los últimos 14 días. El cron gasta hasta 100 por ejecución (`--max-searches 100`); un lock impide que corra a la vez que una tanda manual. Un 429 en `/search` sincroniza el presupuesto como agotado y la ejecución sigue con los `GET` de artistas; un 429 en otro endpoint bloquea Spotify entero (`spotify_bloqueado_hasta`). Cada 429 queda registrado en `spotify_cuota_observada`.
- **Refresh token**: el `.env` / secret es solo el valor inicial. Si Spotify lo rota al renovar, el nuevo se guarda en `spotify_token` (RLS sin políticas) y se usa desde entonces.
- **Mercado fijo `market=ES`** (cambio del 21/10/2026). Primero se usó `market=from_token` para obtener las versiones disponibles en España, pero depende del país de la cuenta, que Spotify ya no devuelve en Development Mode: todas las búsquedas respondieron `403 Insufficient client scope`. `ES` da lo mismo sin depender de la cuenta y no exige volver a autorizar con más scopes. Esos 700 intentos agotaron la cuota de búsqueda, de ahí las protecciones: parar a la primera ante 401/403 (y bloquear Spotify 6 h), parar tras 10 errores seguidos, pausa manual `spotify-pause` / `spotify-resume` que respeta también el cron, y logs de progreso cada 50 entidades.
- **Emparejamiento**: búsqueda `track:"…" artist:"…"` con `market=ES`; se acepta un candidato solo si título y algún artista coinciden con la normalización agresiva en **ambos** lados. Si no, `not_found` (corregible a mano en `name_correction`). Se prefiere el álbum con el que se escucha la pista en Last.fm y se evitan recopilatorios si hay alternativa. Los álbumes no gastan peticiones: se rellenan desde sus pistas, solo si el nombre del álbum coincide. Ajustes del 22/10 (1,9 % de `not_found` en la primera tanda): en el **texto de búsqueda** «&» y «+» se quitan (Spotify escribe «&»; buscar «and» fallaba), aunque al comparar «&» sigue siendo «and»; «unplugged» cuenta como versión; si un **dúo** («A + B», «A & B», «A i B», «A y B», «A x B»…) no da coincidencia, segunda búsqueda con el primer artista (al dúo no se le asigna el ID de ese artista). **Correcciones manuales** en `ingest/correcciones.csv` (tipo, artista, pista, spotify_id, omitir, nota), que se carga en `name_correction` al empezar cada `enrich`; el CSV manda y lo que cambia vuelve a la cola.
- **Orden de la cola** (cada ejecución): 1) pistas recientes (reserva) · 2) pistas con 2+ escuchas, por escuchas · 3) cola larga: **una pista por cada artista sin ID de Spotify**, para tener imagen y géneros de todos cuanto antes · 4) artistas sin ID por nombre (los que ya no esperan a ninguna pista) · 5) resto de la cola larga · 6) artistas con ID → `GET /artists/{id}` (no gasta búsquedas). Estimación (22/10): ~14 días para las ~8.700 pistas con 2+ escuchas pendientes y ~2–3 semanas más para la cola larga.
- **Recopilatorios** (decidido): no se cambia la identidad de `dim_album`. Cada trozo recibe el mismo `spotify_album_id`, `album_type = compilation` y `album_artist_name` de Spotify; las vistas de la Fase 3 agruparán por `spotify_album_id` cuando exista.
- **Tags de Last.fm**: `artist.getTopTags` + `artist.getInfo` (oyentes). Se guardan en bruto en `lastfm_artist_tag` los de peso ≥ 10; los géneros (máx. 10 por artista) se derivan con reglas editables, sin volver a llamar a la API (`rebuild-genres`): **exclusión** (`ingest/tags_excluidos.txt`) de países y gentilicios en cualquier idioma, tags personales y de organización, décadas y años, estados de ánimo y voces, más el tag igual al nombre del artista (se mantiene «latin», que es género, y los géneros con nacionalidad como «spanish pop»); **unificación por regla** (sin mayúsculas, guiones ni espacios; se muestra la forma más usada) y **sinónimos** (`ingest/tags_sinonimos.txt`, p. ej. rnb ← r&b). Informe: `docs/informes/tags.md` (`report-tags`), los 150 géneros con más escuchas. Tags de pista: fuera por ahora.
- **Géneros, decisiones del 22/10**: además se excluyen programas de TV y concursos (x factor, operación triunfo, ot 2017, eurovision y variantes), «acoustic», «instrumental», «dj», «girl groups», «composer», «queer», «oldies» y las **ciudades** (misma regla que los países). Sinónimos: disney → soundtrack, mamma mia → musical, rock español → spanish rock. Una exclusión se aplica también al nombre final de un grupo de sinónimos («esc» → «eurovision» queda fuera). Si Last.fm no devuelve tags con `autocorrect=0`, se reintenta con `autocorrect=1` (sigue redirecciones, p. ej. «Ivan Ferreiro» → «Iván Ferreiro»).
- **Macrogéneros** (`ingest/sona_ingest/macro.py`, migración 0003): 12 familias en este orden de visualización — Pop · Indie y alternativa · Rock y punk · Electrónica y baile · Hip hop y rap · R&B, soul y jazz · Folk, country y cantautor · Latina, urbana y flamenco · Ambient, experimental y clásica · Bandas sonoras y musicales · Reggae y músicas del mundo · Otros — más «Sin género» (artista sin tags útiles, distinto de Otros). Género → macro: primero `ingest/generos_macro.csv` (genero, macro, generico); si no está, por palabras clave en orden Latina → Hip hop → R&B → Folk → Rock → Electrónica → Ambient → Bandas sonoras → Mundo → Indie → Pop (gana la primera; si ninguna, Otros). Las palabras clave valen como subcadena salvo «emo», «ska» y «dub», que solo cuentan al inicio de palabra («sanremo» no es emo). **Macro principal por artista**: suma de pesos de sus géneros de Last.fm por macro, con los `generico = si` a la mitad; gana el mayor y, en empate, el orden de visualización. Cada escucha cuenta solo en el macro principal de su artista. Tablas para la Fase 3: `macro_genre` (orden), `genre_macro` (género → macro, genérico) y `artist_macro_genre` (artista → macro principal); se recalculan con `rebuild-genres` y al final de cada enriquecimiento de Last.fm con artistas nuevos (las vistas deben tratar a un artista sin fila como «Sin género»). Informe: `docs/informes/macrogeneros.md` (`report-macros`).
- **Macrogéneros, decisiones del 23/10**: (1) los genéricos **no se acumulan**: dentro de cada macro solo cuenta el genérico de más peso, a la mitad; los específicos se suman. (2) Prioridad **manual → Last.fm → Spotify**: `ingest/artistas_macro.csv` (artista, macro, nota) manda; si un artista no tiene ningún género de Last.fm se usan sus géneros de Spotify con las mismas reglas (peso 100 cada uno). La fuente queda en `artist_macro_genre.source` (migración 0004). Asignados a mano: Florence + the Machine → Indie y alternativa, Taylor Swift → Pop, Troye Sivan → Pop. (3) Fuera de Otros: se excluyen the voice, tu cara me suena, icarly, nickelodeon, amici, ninja tune, stones throw, legend, friday, fun fun fun fun, actor, actress, lgbt; sinónimos queen of pop → pop, broadway y la llamada → musical, rock en español → spanish rock; asignados lounge y minimal → Electrónica, celtic → Folk, dirty south → Hip hop, surf → Rock, noise y avant-garde → Ambient, urban → R&B. (4) `ingest/generos_macro.csv` del repo es la versión de referencia. Reparto resultante (23/10): Pop 31,2 %, Indie 29,3 %, Electrónica 9,0 %, Otros 1,2 %, Sin género 1,5 %.
- **Historial ampliado de Spotify (adelantado de la Fase 6, 23/10)**: cargado con `load-history` desde `data/spotify_history/` (fuera del repo por `.gitignore`). 465.488 escuchas de pistas (02/05/2017 – 21/10/2026; 178 podcasts fuera; 654 duplicados exactos absorbidos), 32.502 pistas distintas. Privacidad: no se guardan `ip_addr`, `conn_country`, `incognito_mode` ni `offline_timestamp`; `platform` solo como familia (ios, android, windows, cast…). Nombres por URI en `spotify_history_track`; `fact_stream` guarda `ended_at_utc` (= ts) y `started_at_utc` (= ts − ms_played). Las **14.482 escuchas anteriores al primer scrobble** no entran en las estadísticas (Last.fm sigue siendo la fuente de verdad) y se quedan en `fact_stream` para un posible uso en «Viaje en el tiempo». Cruce con Last.fm en `history_match` (1 a 1; nivel A ±10 s, A aprox. y B hasta 5 min con título y artista): 89,7 % de los scrobbles del periodo; informe en `docs/informes/historial.md`. Tamaño: la base pasa a 200 MB (fact_stream 115 MB); el backup comprimido, a 21,8 MB (4 copias ≈ 87 MB de 500 MB de artefactos). Cron: `--max-searches 150` (GitHub lo lanza cada 3–6 h).
- **IDs desde el historial (23/10)**: regla «solo coincide el artista» endurecida (un título debe contener al otro; se descartan 273 emparejamientos de pistas vecinas). `apply-history` asigna `spotify_id_source = 'history'` (URI más frecuente de los scrobbles emparejados por hora; gana sobre la búsqueda en los 214 conflictos) y `'history_name'` (nivel C: mismo título y artista que una URI escuchada; 546 pistas). Resultado: 19.112 de 19.198 pistas con ID; **solo 86 pistas (119 escuchas, 0,11 %) siguen necesitando búsqueda**. Las pistas con ID no se buscan: se completan con `GET /tracks/{id}` conservando el ID del historial. **Cuota de `GET` medida**: ~600 peticiones por ventana de 24 h contada desde el primer `GET`, **compartida entre `/tracks` y `/artists`** y separada de las ~700 búsquedas (298 `GET /artists` + 302 `GET /tracks` aceptadas; la 601 recibió `429 QUOTA_EXCEEDED` con `Retry-After` hasta el fin de la ventana).
- **Presupuestos y completado por ID (23/10)**: dos presupuestos independientes en `ingest_state` — búsquedas `spotify_busquedas` (690/24 h, 10 % reservado a pistas recientes) y GET `spotify_gets` (590/24 h, común a `/tracks` y `/artists`); un 429 de un tipo agota solo el suyo. Pistas y artistas con ID se completan repartiendo cada ejecución según lo pendiente y por escuchas: primero una **búsqueda validada por ID** (solo se acepta si el resultado trae el mismo ID; acierto medido ≈ 80 %, 20 de 25) y, si no aparece, `GET` por ID. **Los artistas nunca se aceptan por nombre**: su ID solo llega al enriquecer una de sus pistas (y si el nombre coincide con un artista de esa pista); los que no lo reciben se quedan sin ID. Cron: `--max-searches 150 --max-gets 130`. Los workflows ya no usan la caché de pip (GitHub la rechazaba por «Egress is over the account limit» y el job se colgaba).
- **Espacio y vigilancia (23/10)**: `fact_stream` y `history_match` compactadas sin perder datos (migración 0009, verificada por recuentos y huella md5; backup previo comprobado): URI → `history_track_key`, textos → `stream_code` (smallint), sin `started_at`/`loaded_at`; vistas `v_stream` y `v_history_match` con las columnas de antes. 115 → 54 MB y 22 → 10 MB; la base pasa de 312 a 239 MB. El backup semanal ejecuta `maintenance`: `VACUUM (ANALYZE)` de las vistas de `analytics`, registro en `db_size_log` y fallo del job por encima de 400 MB.
- **Imágenes en tres tamaños (23/10, migración 0010)**: Spotify da cada imagen en varias URLs (portadas 640/300/64, artistas 640/320/160); se guardan las tres (`*_url`, `*_url_md`, `*_url_sm`). Para lo ya enriquecido, `derive-image-sizes` deriva por el prefijo de `i.scdn.co` solo tras verificar el patrón con ≥ 20 entidades que ya traen los tres tamaños (va en el cron); las portadas de Last.fm se derivan por la ruta (`/i/u/300x300/` → `/i/u/64s/`, 12.196 hechas). Si el patrón no se cumpliera, se volverán a pedir con la cuota sobrante al acabar el enriquecimiento.
- **Acceso de la web (23/10, migración 0011)**: funciones `public.api_*` `security definer` con `search_path` vacío que comprueban que el usuario autenticado es la propietaria (`app_config.owner_email`, solo en la base) y devuelven JSON; solo `authenticated` puede ejecutarlas; `analytics` no es visible para la API. Supabase está en `eu-west-1` → funciones de Vercel en `dub1`.
- **Ejecución**: incremental y enrich son pasos del mismo job horario (`enrich --max-searches 100 --max-requests 200 --max-minutes 3`); con el presupuesto compartido la carga de Spotify avanza sola, sin tandas manuales (que siguen siendo posibles y descuentan del mismo presupuesto). La carga de Last.fm se hizo en local de una vez (22/10).

## 7. Funcionalidades del dashboard

1. **Resumen**: KPIs (escuchas, minutos, artistas / álbumes / canciones únicos, descubrimientos) por día, semana, mes y año, con variación vs. periodo anterior; calendario-heatmap tipo GitHub.
2. **Tops con portadas**: artistas, álbumes y canciones del periodo, con movimiento en el ranking (sube / baja / nuevo / reentrada), estilo Last.week.
3. **Géneros**: distribución, evolución en el tiempo (streamgraph), diversidad y concentración del gusto.
4. **Reloj de escucha**: heatmap hora × día de la semana y reloj radial; laborable vs. fin de semana; qué géneros y artistas suenan a cada hora.
5. **Obsesión del momento**: canción y artista con mayor ratio de escuchas en los últimos 7 días frente a su media histórica; canciones "en bucle"; histórico de obsesiones semanales.
6. **Descubrimientos**: primera escucha de cada artista, nuevos artistas por mes, % de escucha a artistas nuevos vs. conocidos, redescubrimientos (artistas que vuelven tras meses sin sonar).
7. **Rachas e hitos**: días seguidos escuchando música o a un artista, hitos (1.000, 10.000… escuchas), número 1 de cada mes.
8. **Ficha de artista / álbum**: imagen, géneros, evolución de escuchas, canciones top, primera y última escucha, % del álbum escuchado.
9. **Ahora suena**: tarjeta en vivo con la canción actual.
10. **Informes tipo Wrapped**: resumen mensual y anual, compartibles como imagen.
11. **Con historial ampliado**: tasa de skips, shuffle vs. orden, plataforma, minutos reales, cómo empiezan y terminan las escuchas.
12. **Índice mainstream**: a partir de oyentes globales de Last.fm.
13. **Viaje en el tiempo**: "hace un año / hace cinco años escuchaba…" (aprovechando los años de historial de Last.fm).

## 8. Fases

- **Fase 0 — Preparativos** ✅: API key de Last.fm; app en Spotify for Developers; proyecto en Supabase; repositorio privado en GitHub; cuenta de Vercel; solicitar el historial ampliado de Spotify (opcional, tarda).
- **Fase 1 — Datos**: esquema en Supabase, backfill completo de Last.fm, carga incremental programada.
  - ✅ *Completada el 20/10/2026.* Backfill: 109.929 scrobbles desde el 17/07/2017, diferencia 0 con el `playcount` de Last.fm. Incremental horario y backup semanal (≈3 MB comprimido, Postgres 17) verificados en GitHub Actions. Detalle en las decisiones de implementación de §6.
- **Fase 2 — Enriquecimiento**: Spotify (IDs, imágenes, portadas, duración, géneros) + tags de Last.fm, con caché y cola progresiva.
  - ✅ *Completada el 23/10/2026.* Enriquecimiento en marcha y automático en el cron: tags y oyentes de Last.fm de todos los artistas; géneros con reglas editables y 12 macrogéneros (macro principal por artista en `artist_macro_genre`); historial ampliado cargado (`fact_stream`) y cruzado con Last.fm, con ID de Spotify en el 99,6 % de las pistas. Pendiente en segundo plano (lo hace el cron): completar ~18.300 pistas por `GET /tracks` y ~5.800 artistas (imagen y géneros de Spotify) dentro de las cuotas diarias. Detalle en las decisiones de implementación de §6.
- **Fase 3 — Capa analítica**: vistas SQL de KPIs, tops, reloj, comparativas.
  - ✅ *Completada el 23/10/2026.* Esquema `analytics` (no expuesto por la API pública: las vistas materializadas no admiten RLS) con calendario `dim_date`, vistas materializadas diarias (pista, artista, álbum, hora, macrogénero, primera escucha, minutos por pista e información para mostrar) que el cron refresca al final de cada ingesta (`refresh-analytics`), y funciones: `period_bounds`, `kpis`, `series`, `top`, `top_insights`, `clock`, `franjas`, `obsession`, `streaks`, `calendar`, `macro_series`. Definiciones: Europe/Madrid, semana lunes–domingo; comparativa justa (periodo en curso frente al mismo tramo del anterior, con aritmética de calendario: 31/3 − 1 mes = 28/2; el día en curso, hasta la misma hora); escucha = scrobble; minutos = duración de Spotify → mediana del artista → mediana global, con % estimado; álbumes agrupados por artista + nombre sin sufijos de edición y recopilatorios por ID de Spotify («Varios artistas»); tops por escuchas → minutos → más reciente, con ▲ ▼ = NUEVO frente al top 50 anterior; obsesión por exceso sobre la media semanal de 90 días (mín. 5 escuchas, ratio suavizado ≥ 2); racha viva hasta medianoche. Rendimiento medido contra la base real: todas las consultas < 300 ms (la más lenta, top 11–50 del año, 280 ms, incluidos ~50 ms de red). Validación: los 10 primeros artistas de 3 semanas coinciden exactamente con `user.getWeeklyArtistChart`. Informe: `docs/informes/fase3.md`. **Tamaño**: la base pasa a 312 MB de 500 (`analytics` ≈ 90 MB, `fact_stream` 115 MB): vigilar.
- **Fase 4 — MVP web**: login, resumen, tops con portadas, reloj de escucha, ahora suena.
  - ✅ *Completada el 25/10/2026.* Web en producción en **https://sona-one-dusky.vercel.app** (Vercel Hobby, funciones en `dub1`, junto a Supabase en eu-west-1). Next.js 16 (App Router, Cache Components) + Tailwind v4, Node 24. Acceso por enlace mágico (solo la propietaria; registros desactivados) y datos solo desde el servidor a través de funciones `public.api_*` *security definer* que comprueban el email. Pantallas: **Resumen** (KPIs con comparativa justa, Obsesión con «Artista · Álbum», escuchas por día con barras emparejadas, lo más escuchado y calendario anual), **Tops** (artistas / álbumes / canciones con recuento, lista o mosaico, datos destacados, nº 1 sobre su portada desenfocada, podio, hasta el puesto 50) y **Reloj** (reloj radial y mapa de calor hora × día de los últimos 90 días, filtro laborables / fin de semana, franjas del día con su artista), más **Ahora suena** en vivo (Last.fm, una consulta cada 30 s solo con la pestaña visible). Diseño v3 (§10), oscuro primero con modo claro, logo «Onda». Artistas sin foto → portada de su álbum más escuchado. Títulos cortados con tooltip accesible. Cada sección carga por separado (Suspense) con esqueletos y en paralelo. **Latencia medida en producción** (25/10, desde España, sesión iniciada): primer byte ≈ 40 ms; primer pintado 100–360 ms; página completa con todos los datos 190–610 ms (Resumen del año, la más pesada: 410–1.590 ms; el máximo, con la función en frío); cambio de sección sin recargar ≈ 0,5 s. Sin errores en consola. Tests: 21 de la web (Vitest) y 239 de Python, con integración en CI (incluido el día de 25 h del cambio de hora).
  - Añadido en esta fase en la ingesta: **captura diaria de Spotify** (`GET /me/player/recently-played`, 10 GET reservados al día) que sustituye al historial ampliado desde el 21/10: guarda hora, pista y contexto, se cruza con los scrobbles (`played_at` marca el **final** de la canción: desfase mediano 0,9 s) y da ID de Spotify con origen `recently_played` a las pistas nuevas. Primeras 24 h: 92 % de los scrobbles emparejados. Y reserva del 30 % de cada tanda de enriquecimiento para artistas con escuchas en los últimos 30 días.
- **Fase 5 — Analítica avanzada**: obsesión del momento, descubrimientos, rachas, géneros en el tiempo, viaje en el tiempo.
  - ✅ *Completada el 26/10/2026.* Cuatro pantallas nuevas, todas con sus datos en funciones `analytics.*` expuestas como `public.api_*` (solo la propietaria) y consultas < 300 ms medidas contra la base real:
    - **Obsesión** (`/obsesion`): la del momento por canción, artista o álbum (mínimo de 5, 8 y 10 escuchas en 7 días), curva frente a tu «obsesión típica» (mediana de 233 obsesiones pasadas), radar de lo que sube, historial semana a semana o mes a mes (● sigue sonando / ○ olvidada / ↺ ha vuelto; cada semana cuenta en el mes de su jueves) y récords.
    - **Descubrir** (`/descubrir`): artistas nuevos (sin contar jul–dic de 2017), escuchas a lo nuevo, «Se quedaron» (descubiertos escuchados en ≥ 2 días con alguna escucha en 60 días; con menos de 10, en fracción), índice mainstream (oyentes de Last.fm en escala logarítmica, 1.000 = 0 y 10 millones = 100), enganche, «Llegó por» (contexto de recently-played, desde el 24/10), ritmo, cohorte anual, «Te echan de menos», «Han vuelto» y joyas ocultas.
    - **Viaje en el tiempo** (`/viaje`): tal día como hoy (día, semana o mes), ficha de cada año con su frase automática (plantillas aprobadas: lo que hace especial al año + la historia de su artista nº 1), eras como discografía (regla v3 por semestres; nombre «<Género> con <artista nº 1>», «Vuelta al <género>», y si repite el de la anterior, el que más crece entre los 3 que definen la era y ya sonaban antes), canción nº 1 de cada año, año de lanzamiento (edición más antigua; 73–79 % de cobertura) e hitos.
    - **Géneros** (`/generos`, semana · mes · año · siempre): mezcla por los 7 grupos de color con la ficha de cada uno, variedad (Shannon sobre 12 macrogéneros sin «Sin género», 0–100), macrogéneros que sonaron, microgéneros (3 etiquetas principales por artista, sin las genéricas), río por trimestre (SVG en el servidor con `d3-shape`) con las eras de Viaje como marcas, tu día en géneros con las franjas del Reloj y frases automáticas precisas («le quita el nº 1 a…» / «se coloca en el nº 1»; «a todas horas» solo con las cuatro franjas ≥ 30 escuchas; dos porcentajes en vez de multiplicadores).
    - **Comunes**: imágenes al doble de su tamaño en pantalla (Spotify y Last.fm, `sizedImage`); «Foto de» y color ambiental solo con fotos reales de artista; sin bordes, franjas ni brillos de color en tarjetas; filas deslizables con botones ‹ › en escritorio; app instalable en el iPhone (manifest, standalone, zonas seguras); acceso con correo y contraseña (enlace por correo como alternativa).
    - Vistas materializadas nuevas (se refrescan con la analítica, ~40 s en total): `mv_obsession_week`, `mv_obsession_typical`, `mv_loop_records`, `mv_artist_year`, `mv_daily_mainstream`, `mv_release_year`, `mv_year_summary`, `mv_eras`, `mv_artist_micro`, `mv_daily_franja_macro`. **Tamaño**: la base estaba en 297 MB de 500 (`analytics` 141,8 MB); tras la compactación del 26/10, 247,5 MB.
    - Tests: 73 de la web (Vitest) y 275 de Python (60 de integración en CI, con eras, Viaje, Descubrir y Géneros sobre datos sintéticos).
  - **Espacio (26/10/2026, tras cerrar la fase):** diagnóstico y compactación puntual de 5 vistas de la Fase 3 hinchadas por los refrescos `CONCURRENTLY` de los días de enriquecimiento masivo: la base pasa de **297,4 a 247,5 MB** (`analytics` de 141,8 a 92,0 MB) con `VACUUM (FULL, ANALYZE)`, contenido idéntico comprobado, 6,7 s de compactación y 21,4 s de operación con el cron pausado. Detalle en `docs/informes/espacio-2026-10-26.md`. (El dato de «205 MB en analytics» que se dio antes era un error de suma: eran 141,8.) Desde entonces, el mantenimiento semanal guarda en `db_size_log.analytics_views` el tamaño de cada vista frente a su referencia compacta y avisa (job en error → correo de GitHub) si hay hinchazón significativa: una vista +30 % y +3 MB, o 15 MB entre todas. La compactación queda como procedimiento **manual** (`compact-analytics`, `docs/compactacion.md`), sin `VACUUM FULL` programado. Los índices `clave::text` de Obsesión se mantienen (4,7 MB; se revaluará si el espacio aprieta).
- **Fase 6 — Extras**: historial ampliado (skips, plataforma), informes Wrapped, PWA.
  - Idea (25/10/2026): **crear playlists en Spotify desde Sona** (top del periodo, descubrimientos, «Te echan de menos»…). Requiere reautorizar Spotify con permisos de playlist (`playlist-modify-private`); no empezar hasta la Fase 6.
  - **Escuchas desde Spotify (02/12/2026):** la API de Last.fm exige Pro desde el 01/12/2026. Decisión: cargar las escuchas nuevas solo desde Spotify (cada 15 min, sin cambio de esquema) y vigilar si se pierde alguna. ListenBrainz (importando Last.fm) quedó descartado de momento: no se pudo conectar. Detalle y vigilancia: `docs/sincronizacion.md`.
  - **Escuchas desde ListenBrainz (09/12/2026):** la propietaria consiguió conectar Last.fm a ListenBrainz, que importa sus scrobbles con su propia clave. Sona lee su API pública cada 15 min; las escuchas del 01 al 09/12 que entraron desde Spotify se sustituyeron por las de ListenBrainz (230 → 243: Spotify perdía las canciones sin terminar). Spotify queda de reserva, con aviso en la web si ListenBrainz se retrasa más de 3 h. Detalle: `docs/sincronizacion.md`.
  - **«Ahora suena» desde Spotify (09/12/2026):** la web lo pide a la base (`api_now_playing`), que a su vez lo pide al servicio de ingesta como mucho una vez por minuto; máximo 150 consultas al día a Spotify, dentro de una reserva del presupuesto común de GET. El aviso del backup semanal solo salta si la hinchazón de analytics crece. Detalle: `docs/sincronizacion.md` y `docs/compactacion.md`.
  - **Canción del mes y del año (10/12/2026):** en el Resumen, con Mes o Año, el panel de Obsesión de la semana (que solo miraba la última semana del periodo y solía salir vacío) pasa a «Canción del mes» / «Canción del año»: la nº 1 de Tops → Canciones del periodo, con sus escuchas, el % de todas las del periodo y una minigráfica por mes (Año) o por semana recortada al mes (Mes); «· hasta hoy» si el periodo está en curso. El degradado de la cabecera toma su portada. Día y Semana siguen con la obsesión. `api_period_song` (una sola pasada por el periodo: ~80 ms; ~0,6 s la primera vez que se consulta un año).
  - **En curso (26/10/2026): sección «Playlists», empezando por «Obsesiones mensuales»**: las 30 canciones más escuchadas de cada mes (orden de Tops), congeladas 72 h después de terminar el mes (hora de Madrid), con el ID de Spotify consultado al guardar. **Decisión del 27/10/2026:** el mes actual se puede guardar ya; «Guardar cambios» sustituye canciones y orden en la misma playlist privada, conservando su enlace. El mes actual se abre por defecto. Tras el congelado se usa la selección definitiva, que también se guarda manualmente. Nunca se crea ni actualiza Spotify automáticamente. La web no tiene claves de Spotify: `api_playlist_request` (comprueba la propietaria) → pg_net con el secreto del Vault → servicio de ingesta `/api/playlist` → Spotify. Si Spotify crea la playlist pero falla al añadir canciones, el siguiente intento completa la misma (se guarda su ID y las canciones se sustituyen con `PUT`, sin duplicar); si falta un ID o Spotify rechaza una canción, se muestra antes y solo se guarda incompleta si se pide expresamente. **Decisión del 16/11/2026:** nombre con formato «mes año» («octubre 2026»), en la web y al crearla en Spotify; las ya creadas se siguen por su ID aunque se renombren allí. **Decisión del 17/11/2026:** solo entran canciones con al menos 2 escuchas en el mes; si no llegan a 30, la playlist se queda con las que haya. Se aplicó también a los meses ya congelados (solo cambió agosto de 2017: 30 → 7; sin playlist en Spotify). Las playlists de tus eras no cambian (50, sin mínimo).
  - **Playlists de tus eras (16/11/2026, publicada):** una por cada era de Viaje en el tiempo (`mv_eras`), con sus 50 canciones más escuchadas dentro de la era, en el orden de Tops y sin límite por artista. Nombre: sus años («2017-2019»); la era abierta llega hasta el año en curso («2024-2026») y, si se guarda, Sona no la renombra después. Ninguna se congela: la actual se guarda y se actualiza con «Guardar cambios» cuando la propietaria quiera. Mismo flujo que las mensuales (privada, comprobación previa, `PUT` sobre la misma playlist): tipo `eras` en `spotify_playlist_created`/`playlist_job` con `period` = inicio de la era; `api_era_playlists` y `api_era_playlist_request`. Si una era cambiara de fecha de inicio al recalcularse, su playlist sigue en Spotify pero deja de mostrarse junto a la era.

## 9. Forma de trabajo

- **Decisión del 27/10/2026:** rediseño de Playlists aprobado para publicar: tarjeta mensual compacta, canciones plegadas, selector mensual en diálogo, secciones por periodo/selecciones/listas creadas y cifras de estado. La estructura anual queda preparada. Referencia y validación en `docs/design/playlists-diseno-2026-10-27.md`. Antes de iniciar cualquier nuevo trabajo de 04 Géneros, consultar a la propietaria.

- **Este Project (claude.ai)**: dirección del proyecto, decisiones, diseño y mockups. Este documento es la fuente de verdad.
- **Claude Code**: implementación (repo, esquema SQL, scripts Python, web). Al empezar, copiar este documento al repo como `CLAUDE.md` (o `docs/proyecto.md` referenciado desde `CLAUDE.md`) y mantenerlo sincronizado cuando cambien decisiones.
- Los mockups del canvas de diseño son la referencia visual para la web.

## 10. Identidad visual (v3, decidida)

- **Sistema v3**, detallado en `CLAUDE.md` (sección «Diseño de la web») y en `docs/design/fuentes-v3/`: oscuro primero con modo claro completo, barra superior con efecto cristal, paneles de superficie, acento rojo (#FA2D48 / #D81F41), Inter / fuente del sistema, color ambiental a partir de la portada destacada. Sustituye a las propuestas v1 y v2 (lavanda, Bricolage Grotesque, navegación «tracklist»).
- **Logo «Onda»**: kit en `docs/brand/sona-logo/`.
- **Gráficos**: sin librería; barras, reloj radial, mapas de calor y calendario en HTML/SVG dibujados en el servidor (con `aria-label` y tabla de datos accesible). El río de géneros de la Fase 5, igual, con `d3-shape` solo para las curvas.

## 11. Decisiones abiertas

- ~~Validar la identidad visual.~~ Decidido: sistema v3 y logo «Onda» (§10).
- ~~Frecuencia exacta del cron (30 vs. 60 min).~~ Actualizado el 26/10: ingesta cada 15 min desde Supabase; enriquecimiento independiente cada 4 h en GitHub.
- Agrupar versiones de una misma canción ("Remastered", "Live"…) en los tops.
- Álbumes recopilatorios (partidos por artista en Fase 1): revisar en Fase 2.
- Si se carga el historial ampliado y en qué fase.
