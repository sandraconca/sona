# Compactación manual de las vistas de `analytics`

Las vistas materializadas se refrescan con `REFRESH … CONCURRENTLY` (no bloquean la web).
Cada fila que cambia se borra y se reinserta. El autovacuum y el `VACUUM` semanal dejan ese
espacio **reutilizable, pero no encogen los ficheros**. Si muchas filas cambian a la vez (por
ejemplo, días de enriquecimiento masivo de duraciones o álbumes), las vistas se hinchan.

Decisión del 26/10/2026: **vigilar cada semana y compactar solo a mano**, cuando las medidas lo
justifiquen. No hay `VACUUM FULL` programado: bloquea cada vista unos segundos.

## Vigilancia (automática, semanal)

El workflow «Backup semanal» (domingos 03:40 UTC) ejecuta `python -m sona_ingest maintenance`:

- `VACUUM (ANALYZE)` de todas las vistas de `analytics`.
- Una fila en `db_size_log`:
  - tamaño de la base y los 10 objetos mayores;
  - en `analytics_views`, **cada vista** con datos, índices, TOAST, filas, filas muertas, tamaño
    compacto esperado y exceso.
- El tamaño compacto esperado sale de la **referencia** guardada en
  `ingest_state.analytics_compact_baseline`: bytes por fila medidos justo después de compactar.
  Una vista nueva toma su referencia la primera semana.
- **Aviso** (el job termina con error y GitHub manda un correo) si:
  - la base pasa de 400 MB, o
  - hay **hinchazón significativa** (una vista supera en un 30 % y en 3 MB su tamaño compacto,
    o el exceso entre todas llega a 15 MB) **y además crece**: el exceso total supera en 5 MB el
    mayor de las 4 medidas anteriores. Sin medidas anteriores basta con que sea significativa.
  - Decisión del 09/12/2026: del 01/11 al 06/12 el aviso saltó cada domingo por unos 27 MB de
    exceso que no se movían (el espacio muerto se reutiliza; compactar en octubre solo duró una
    semana). Una hinchazón estable ya no avisa; el resumen la muestra como «estable, sin aviso».
- El resumen de la ejecución en GitHub (pestaña *Summary*) muestra la tabla por vista.

Consulta de la evolución:

```sql
select measured_at, round(db_bytes / 1048576.0, 1) as mb,
       (select round(sum((v ->> 'excess')::bigint) / 1048576.0, 1)
          from jsonb_each(analytics_views) e(k, v)) as exceso_mb
  from db_size_log order by measured_at;
```

## Procedimiento (cuando llegue el aviso)

**0. Estimar** (no toca nada: copias temporales con los mismos índices y ROLLBACK):

```powershell
.\.venv\Scripts\python.exe -m sona_ingest compact-analytics
```

Marca con «merece la pena» las vistas donde se recuperan ≥ 2 MB y ≥ 20 %, y sugiere el `--views`.
Si no sugiere nada, no se compacta.

**1. Copia reciente comprobada.**

1. Lanzar *Actions → Backup semanal → Run workflow*.
2. Comprobar que termina bien y que el artefacto `sona-AAAAMMDD.dump.gpg` tiene un tamaño parecido al de
   la semana anterior (12 MB el 26/10). Desde el 10/12/2026 va cifrado con el secreto `BACKUP_PASSPHRASE`
   (el repositorio es público).
3. Si se quiere más seguridad, descargarlo, descifrarlo
   (`gpg --decrypt -o sona.dump sona-AAAAMMDD.dump.gpg`) y comprobar la cabecera `PGDMP`.

La copia es del esquema `public` (los datos de verdad). `analytics` es derivado: se reconstruye
con las migraciones y un refresco.

**2. Ventana tranquila**, sin enriquecimiento en marcha: Actions sin ejecuciones *in progress* y
lejos de las horas pares UTC, cuando se lanza el enriquecimiento cada 4 h.

**3. Compactar** solo las vistas sugeridas:

```powershell
.\.venv\Scripts\python.exe -m sona_ingest compact-analytics --apply --backup-checked --views mv_scrobble,mv_daily_track
```

El comando:

- se niega si hay una ingesta o un refresco en marcha;
- toma los bloqueos de ingesta y de analítica (los refrescos de Vercel, GitHub y la CLI esperan)
  y pausa el cron `sona-sync`;
- hace `VACUUM (FULL, ANALYZE)` vista a vista, con `lock_timeout` de 10 s y 3 reintentos;
- comprueba filas y suma de comprobación antes/después;
- guarda la nueva referencia compacta;
- en un `finally` reactiva el cron y libera los bloqueos, aunque falle un paso.

Si hay que parar también los workflows de GitHub, hacerlo antes con
`gh workflow disable enrich.yml` (y `enable` al terminar). Con los bloqueos basta para que
no refresquen a la vez.

**4. Comprobar después.**

- El cron vuelve a estar activo:

  ```sql
  select active from cron.job where jobname = 'sona-sync';
  ```

- La siguiente sincronización programada termina bien: `cron.job_run_details` *succeeded*,
  `net._http_response` 200 y `ingest_state.sync_succeeded_at` actualizado (ver
  `docs/sincronizacion.md`).
- La web: el pie dice «comprobadas hace X min» y las pantallas cargan sin error.
- Tiempos de consulta < 300 ms: Resumen, Tops del año, Géneros «Siempre».
- Anotar el ahorro y la duración en `docs/informes/`.

## Historial

| Fecha | Vistas | Antes → después | Duración | Informe |
|---|---|---|---|---|
| 26/10/2026 | mv_scrobble, mv_daily_track, mv_daily_album, mv_daily_artist, mv_album_info | 297,4 → 247,5 MB | 6,7 s de compactación (21,4 s en total) | `docs/informes/espacio-2026-10-26.md` |
