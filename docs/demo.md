# Demo pública

La web real es personal (login con el correo de la propietaria). Para enseñarla
existe una **demo pública**: la misma web, sin login, con los datos reales de
escucha **congelados el 31/12/2025** y navegable desde el 1/1/2023:
**https://sona-uigs.vercel.app**

## Cómo funciona

- **Proyecto de Vercel propio** (`sona-demo`), con la misma carpeta `web` que
  producción y **una sola variable**: `NEXT_PUBLIC_SONA_DEMO=1`. No tiene claves
  de Supabase ni de Spotify: no hay ninguna base de datos detrás.
- **Datos**: `web/demo-data/*.json.gz` guarda las respuestas de las funciones
  `public.api_*` para cada día, semana, mes y año de la demo (unas 13.300, 7,4 MB
  comprimidos). `web/src/lib/demo.ts` las lee en lugar de llamar a Supabase.
  Una combinación que no esté en la foto muestra «No disponible en la demo» y
  deja `[demo] sin datos: …` en los logs.
- **«Hoy»** es el 31/12/2025 (`web/src/lib/demo-config.ts`); las flechas de
  periodo no bajan del 1/1/2023 y los «hace X» se cuentan desde las 23:30 de ese día.
  La vista Semana (y la portada) abre la semana del 22 al 28/12/2025: la del
  29/12 apenas tiene escuchas.
- **Solo lectura**: Playlists se ve, pero no guarda nada en Spotify; no hay
  cuenta ni cierre de sesión; «Ahora suena» es la última escucha de 2025.
- Producción no cambia: sin la variable, todo el código de la demo queda inactivo.

## Regenerar la foto

Solo hace falta si cambian las funciones `api_*` o lo que pinta la web.

1. GitHub → Actions → **Demo (foto de los datos)** → *Run workflow*. Tarda unos
   5 minutos. Monta un Postgres desechable en el runner con el reloj retrasado al
   31/12/2025 (libfaketime), copia de producción **solo leyendo** las escuchas
   hasta esa fecha, artistas, álbumes, canciones, géneros y las selecciones
   mensuales (nada de correo, tokens, playlists de Spotify ni configuración),
   refresca analytics y guarda las respuestas (`ingest/sona_ingest/demo.py`).
2. Descargar el artefacto en su sitio y subirlo:

   ```powershell
   Remove-Item -Recurse -Force web/demo-data
   gh run download <id> -n demo-data -D web/demo-data
   ```

3. Probar en local con la configuración `web-demo` de `.claude/launch.json`
   (puerto 3001) antes de hacer commit.

Para cambiar el rango, `DEMO_TODAY` y `FIRST_DAY` en `demo.py` y sus
equivalentes en `demo-config.ts` tienen que coincidir.
