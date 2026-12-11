# Sincronización de escuchas

Last.fm → Supabase Cron (cada 15 min) → función Python en Vercel → tablas y estadísticas.
Spotify y los tags siguen en GitHub Actions, en un workflow independiente cada 4 horas.
El cron de GitHub puede retrasarse sin detener la llegada de escuchas.

**Activado el 26/10/2026.** Endpoint: `https://sona-ingest.vercel.app/api/sync`.
Primera ejecución programada verificada: 13:30 de Madrid, HTTP 200 y
`sync_succeeded_at` actualizado a las 13:30:06. Respaldo de GitHub reducido a
05:17 UTC diario. Ambos proyectos están conectados a `main` del mismo repositorio.

La función reutiliza el código Python existente, su normalización, deduplicación,
paginación y ventana de recuperación de 48 horas. No guarda «Ahora suena» como
escucha: espera al scrobble confirmado de Last.fm. No necesita credenciales de Spotify.

## Despliegue

1. Crear un segundo proyecto en la cuenta existente de Vercel, conectado al mismo
   repositorio, con **Root Directory `ingest`**, framework **Other** y sin build de
   Next.js. El proyecto de la web conserva `web` como raíz. Vercel instala las
   dependencias de `pyproject.toml`; `api/sync.py` es la función Python.
2. Variables de producción del proyecto de ingesta: `LASTFM_API_KEY`, `LASTFM_USER`,
   `SUPABASE_DB_URL` (Session pooler 5432) y `CRON_SECRET`. Generar este último con
   `secrets.token_urlsafe(32)` y guardarlo también en `.env` local, nunca en Git.
   El endpoint solo admite POST con ese bearer; GET devuelve 405. No copiar las
   claves de Spotify ni las credenciales de acceso de la propietaria.
3. Aplicar la migración `20261026000006_estado_sincronizacion.sql` con
   `python -m sona_ingest migrate`. Es compatible con la web anterior.
4. Desplegar la ingesta y la web. La URL de producción del endpoint debe poder
   recibir llamadas sin sesión de Vercel, pero sigue protegida por `CRON_SECRET`.
   Los despliegues preview pueden conservar la protección de Vercel.
5. Desde `ingest/`, ejecutar:

   ```powershell
   .\.venv\Scripts\python.exe -m sona_ingest.configure_cron --url https://TU-PROYECTO.vercel.app/api/sync
   ```

   El comando prueba primero una sincronización completa. Solo si recibe éxito,
   habilita `pg_cron` y `pg_net`, guarda URL/token en Vault y programa `sona-sync`.
   Repetirlo actualiza el mismo job. No expone Vault ni las colas a los usuarios web.
6. Verificar al menos una llamada PROGRAMADA: `cron.job_run_details` confirma
   que se envió la petición; `net._http_response` confirma el resultado HTTP; y
   `ingest_state.sync_succeeded_at` confirma que llegó a importar y publicar.
   Un cron SQL «succeeded» por sí solo no significa que la función HTTP funcionó.
7. Mantener el respaldo de `.github/workflows/ingest.yml` en `17 5 * * *` y
   `workflow_dispatch` para recuperaciones manuales. Si se repite una migración,
   no reducir el respaldo hasta verificar el nuevo reloj.

## Fuente de las escuchas: ListenBrainz (09/12/2026)

La propietaria conectó su cuenta de Last.fm a ListenBrainz (usuario en `ingest_state.listen_source.user`, importación desde el
30/11/2026). ListenBrainz lee Last.fm con su propia clave, así que el «Pro Required» no le afecta, y publica
las escuchas en una API pública sin claves. Comprobado el 09/12/2026: en el tramo con datos de las dos
fuentes, mismas horas al segundo y mismos nombres que la API de Last.fm. Contra lo que entró desde Spotify
del 01 al 09/12: a Spotify le faltaban 19 escuchas (canciones sin terminar, sobre todo), 4 eran escuchas
cortas que Last.fm no cuenta y 8 tenían la hora desplazada entre 6 y 26 min (el inicio estimado con
«final − duración» falla si hay pausas).

- **Interruptor:** `ingest_state.listen_source` = `{source: listenbrainz, since, user, changed_at, previous}`.
  `python -m sona_ingest use-listenbrainz --user …` simula (todo dentro de una transacción que se deshace);
  con `--apply` copia antes en `data/copias/` las escuchas posteriores al corte y las sustituye por las de
  ListenBrainz en una sola transacción. Aplicado el 09/12/2026 a las 11:49: salieron 230, entraron 243
  (copia `data/copias/escuchas-antes-de-listenbrainz-20261209T1049.json`; volcado completo del mismo día
  en `data/copias/sona-20261209.dump`; el artefacto de GitHub Actions se borró al hacer público el repositorio).
- **Cada 15 min:** lo posterior al último scrobble menos 48 h (los scrobbles sin conexión llegan tarde),
  nunca antes del corte. La carga idempotente (segundo + pista) evita duplicados. Solo se aceptan escuchas
  del importador de Last.fm (`submission_client`): si algún día se conecta Spotify directamente a
  ListenBrainz, sus escuchas tendrían otras horas y duplicarían.
- **Retraso:** ListenBrainz importa de Last.fm cada cierto tiempo; las escuchas llegan a Sona entre unos
  minutos y alrededor de una hora después.
- **Spotify de reserva:** cada sincronización captura las últimas 50 escuchas (1 GET) y las empareja con
  los scrobbles, sin añadir nada. Un fallo de Spotify no tumba la sincronización (queda en
  `ingest_state.listen_source_health.spotify`).
- **Aviso:** si Spotify registra ≥ 3 escuchas que empiezan después de la última de ListenBrainz y la
  primera acabó hace más de 24 h, `listen_source_health.alert` se activa y la web lo muestra bajo
  «Estadísticas cada 15 min» (`api_updated_at.source_alert`). Desaparece en cuanto llega una escucha posterior.
  No hay cambio automático de fuente. El margen es de 24 h (3 h hasta el 11/12/2026) porque ListenBrainz
  importa de Last.fm por tandas: medido del 09 al 10/12, entre tandas pasan de 2,5 a 13 h y cada escucha
  tarda de 2 a 6 h en llegar (hasta 15 h de noche).
- **Vigilancia:** `python -m sona_ingest report-listens`: escuchas por día, última recibida, errores, estado
  de la reserva y las escuchas que solo vio Spotify. En esa lista salen también las que Spotify fechó con
  la hora desplazada (no se emparejan a más de 5 min), así que no todas son pérdidas.
- **Sin la API de Last.fm siguen parados:** los tags y oyentes de artistas nuevos.

## «Ahora suena» desde Spotify (09/12/2026)

- La web pregunta a `/api/now-playing` cada 30 s con la pestaña visible; la ruta llama a
  `api_now_playing()` (comprueba la propietaria).
- Si la última petición al servicio tiene más de 60 s, la función pide con pg_net (Vault:
  `sona_sync_url` con `/api/now-playing`, `sona_sync_token`) que la actualice, y devuelve lo guardado.
  El servicio llama a `GET /me/player/currently-playing` y lo deja en `ingest_state.now_playing`
  (`now_playing.py`). La web va, como mucho, alrededor de 1 minuto por detrás.
- **Cuota:** máximo propio de 150 consultas cada 24 h (`ingest_state.spotify_now_playing`) y, además,
  descuenta del presupuesto común de GET dentro de la reserva (`GET_RESERVE` = 280: 130 escuchas +
  150 «Ahora suena»). El enriquecimiento puede usar 310 GET al día (antes 460; en diciembre usaba ~100).
- **Sin nada sonando, en pausa, cuota agotada o Spotify bloqueado:** «Última escucha», lo más reciente
  entre la última canción que se vio sonar en Spotify y el último scrobble.

## Fuente de las escuchas: Spotify (02/12/2026, sustituida el 09/12/2026)

Desde el 01/12/2026 Last.fm responde «error 33: Pro Required» a toda lectura. La propietaria decidió
cargar las escuchas solo desde Spotify y vigilar si se pierde alguna.

- **Interruptor:** `ingest_state.listen_source` = `{source: spotify, since: …}`. Se activa con
  `python -m sona_ingest use-spotify`; el corte (`since`) es el último scrobble de Last.fm. No cambia el esquema.
- **Cada 15 min:** últimas 50 escuchas (1 GET), emparejado con los scrobbles que ya existan y alta en
  `fact_scrobble` de las posteriores al corte, enlazadas con `spotify_recent_play` en la misma transacción.
- **Hora:** Spotify marca el final; se guarda el inicio estimado (final − duración).
- **Pista:** mismo artista principal y título exactos → mismo ID de Spotify → pista nueva.
- **Cuota:** 130 de los 590 GET diarios quedan reservados a las escuchas (96 sincronizaciones al día); desde el 09/12, 280 con «Ahora suena».
- **Qué se puede perder:** canciones que no se terminan (Spotify suele omitirlas; Last.fm contaba desde la
  mitad) y lo que quede fuera si entre dos capturas hay más de 50. En noviembre, hasta un 13 % de los
  scrobbles no estaba en Spotify, capturando solo unas 2 veces al día.
- **Vigilancia:** `python -m sona_ingest report-spotify` (por día, posibles huecos, esperas, errores y total).
  El total se compara con «Scrobbles» del perfil de Last.fm: el 26/11/2026 coincidían (111.728). La comparación
  vale mientras Spotify siga enviando scrobbles a Last.fm.
- **Volver a Last.fm (Pro):** no basta con cambiar el interruptor. El incremental volvería a pedir 48 h y
  duplicaría; hay que conciliar antes lo cargado desde Spotify. El código se niega mientras la fuente sea Spotify.
- **Sin Last.fm quedan parados:** «Ahora suena», y los tags y oyentes de artistas nuevos (tareas pendientes).

## Comportamiento y fallos

- La web consulta `/api/sync-status` cada minuto, solo con la pestaña visible.
  Cuando cambia la versión de la analítica, `router.refresh()` recupera los datos
  conservando filtros y scroll. También se actualiza al cambiar de día en Madrid.
- Tras 30 minutos sin sincronización correcta aparece un aviso sobre las métricas.
  No se usa la fecha de la última canción como indicador de salud: no escuchar
  música no es un fallo. Un error de red de la web tiene un mensaje diferente.
- Sin nuevas escuchas, se comprueba Last.fm y se actualiza la marca de éxito sin
  recalcular todas las vistas. Si un refresco quedó incompleto, `source_loaded_at`
  obliga a repetirlo incluso cuando las escuchas ya estaban guardadas.
- Los bloqueos de Postgres evitan ingestas duplicadas y serializan los refrescos
  analíticos de Vercel, GitHub y CLI. Un endpoint ocupado devuelve 409; un fallo,
  503. El próximo ciclo recupera el rango pendiente sin duplicados.
- Last.fm tiene un presupuesto de tiempo de 100 s por petición al endpoint y la
  función un máximo de 300 s. Ante una caída prolongada, ejecutar
  `python -m sona_ingest sync` localmente o el workflow manual para recuperar.
- Se conservan 14 días de logs de estos dos jobs de cron; `pg_net` limpia sus
  respuestas según su retención. Las escuchas y `ingest_run` no se borran.

## Playlists (Fase 6)

El mismo servicio atiende `POST /api/playlist`, con el mismo `CRON_SECRET`. No lo llama el cron:
lo llama pg_net desde `api_playlist_request` cuando la propietaria pide comprobar o crear una
playlist o guardar sus cambios en la web. Se permite el mes actual: antes del congelado se usa
la selección actual, y después, la definitiva. Los guardados posteriores sustituyen canciones y
orden en la misma playlist de Spotify, sin duplicarla. El cron nunca actualiza su contenido.
Solo procesa peticiones que estén en cola en `playlist_job`. Las claves de la
app de Spotify las lee del Vault (`spotify_client_id`, `spotify_client_secret`) y el refresh token
de `spotify_token`. Cada sincronización congela además las «Obsesiones mensuales» de los meses que
cumplen 72 h cerrados. Ver `docs/spotify-autorizacion.md`.

## Operación y coste

96 llamadas al día (2.880 en 30 días). La función pasa la mayor parte del tiempo
esperando a Last.fm/Postgres y evita refrescos cuando no hay cambios. Revisar
CPU, memoria y transferencia en Vercel y carga/tamaño en Supabase después de
activar; estar dentro de los planes gratuitos depende también del resto de uso.
No se habilitan planes de pago. El cron de Vercel Hobby no sirve para esta
frecuencia (solo diario), por eso el reloj reside en Supabase.

Diagnóstico de solo lectura:

```sql
select jobid, jobname, schedule, active from cron.job where jobname like 'sona-sync%';
select key, value, updated_at from public.ingest_state
where key in ('sync_succeeded_at', 'incremental', 'analytics_refreshed_at');
select jobid, status, start_time, end_time, return_message
from cron.job_run_details
where jobid in (select jobid from cron.job where jobname = 'sona-sync')
order by start_time desc limit 5;
select id, status_code, timed_out, error_msg, created
from net._http_response order by created desc limit 5;
```

Para pausar sin borrar configuración:
`select cron.alter_job((select jobid from cron.job where jobname = 'sona-sync'), active := false);`
Reactivar con `active := true`. El workflow de respaldo y el comando `sync` siguen disponibles.

Referencias: [Supabase Cron](https://supabase.com/docs/guides/cron),
[Python en Vercel](https://vercel.com/docs/functions/runtimes/python),
[límites del cron de Vercel](https://vercel.com/docs/cron-jobs/usage-and-pricing).
