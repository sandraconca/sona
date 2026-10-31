# Autorizar Spotify (y renovarlo cada 6 meses)

Sona usa tu cuenta de Spotify con el flujo *Authorization Code*: autorizas una vez y queda un
**refresh token** con el que el servidor pide accesos de 1 hora.

## Reglas vigentes (comprobadas el 26/10/2026 en la documentación de Spotify)

- **El refresh token caduca a los 6 meses de autorizar** (apps existentes desde el 20/07/2026).
  - Renovar el acceso no lo alarga.
  - Al caducar, Spotify responde `400 invalid_grant` y no sirve reintentar: hay que volver a
    autorizar, y eso empieza otros 6 meses.
- **Rotación**: Spotify *puede* devolver un refresh token nuevo al renovar el acceso. Sona lo guarda
  en la base (`spotify_token`) y usa ese a partir de entonces. Si no devuelve ninguno, sigue con el
  que tenía.
- **Development Mode** (desde febrero/marzo de 2026):
  - la cuenta propietaria necesita Premium;
  - máximo 5 usuarios;
  - sin consultas por lotes.
- **Playlists**:
  - se crean con `POST /me/playlists`;
  - las canciones se añaden o sustituyen en `/playlists/{id}/items` (antes `/tracks`, eliminado);
  - una playlist privada exige el permiso `playlist-modify-private`;
  - Sona también pide `playlist-read-private`, para encontrar una playlist que se creara sin llegar
    a registrarse y no duplicarla;
  - cambiar una playlist **pública** exige `playlist-modify-public`. Sona las crea privadas, pero
    desde el 31/10/2026 pide también este permiso para poder guardar cambios en una que hayas hecho
    pública en Spotify. Sin él, Spotify responde 403 y Sona dice «Esta playlist es pública en
    Spotify…».

## Dónde está cada cosa

| Qué | Dónde | Lo usa |
|---|---|---|
| Refresh token (el vigente, con fecha de autorización y permisos) | Supabase, tabla `spotify_token` | Enriquecimiento (GitHub) y servicio de ingesta (playlists) |
| Refresh token inicial | `.env` local y secret `SPOTIFY_REFRESH_TOKEN` de GitHub | Respaldo si el de la base falla |
| Claves de la app (client ID y secret) | `.env`, secrets de GitHub y **Vault de Supabase** (`spotify_client_id`, `spotify_client_secret`) | El Vault, el servicio de ingesta (`sona-ingest`) |

El proyecto web (`sona`) **no tiene claves de Spotify**. El botón de la web llama a una función de
la base que comprueba que eres tú. La base avisa al servicio de ingesta con el secreto del Vault.

## Qué verás cuando toque reautorizar

- **30 días antes de caducar**: en *Playlists*, un aviso «La autorización de Spotify caduca en N
  días (el …). Renuévala antes…».
- **Si ya caducó o se retiró el acceso**: en *Playlists*, «Spotify ha dejado de aceptar la
  autorización de Sona…», con los botones de crear desactivados. Además, el workflow de
  enriquecimiento de GitHub falla y te llega el correo. La ingesta de escuchas (Last.fm) **no se
  ve afectada**.
- **Si la autorización no incluye el permiso de playlists**: «Falta autorizar en Spotify el permiso
  para crear playlists privadas».
- **Si falta el permiso de playlists públicas** (autorizaciones anteriores al 31/10/2026): un aviso
  «Para guardar cambios en una playlist que hayas hecho pública en Spotify, vuelve a autorizar…».
  No bloquea nada: las privadas se siguen guardando.

## Pasos para autorizar o renovar

1. **Comprueba la app en el panel de Spotify for Developers** (developer.spotify.com → Dashboard →
   la app de Sona → *Settings*):
   - en *Redirect URIs* sigue estando `http://127.0.0.1:8888/callback`;
   - en *User Management* está tu cuenta;
   - tu cuenta sigue siendo Premium.
2. **Autoriza desde tu ordenador**. En PowerShell, dentro de la carpeta `ingest`:

   ```powershell
   .\.venv\Scripts\python.exe -m sona_ingest spotify-auth
   ```

   - Se abre Spotify en el navegador con la lista de permisos, incluidos crear y editar tus
     playlists privadas y ver tus playlists privadas. Pulsa **Aceptar**.
   - La página dice que ya puedes cerrarla.
   - En la terminal verás «Refresh token guardado en .env» y «… también en la base», con los
     permisos concedidos.
   - El token no se muestra en ningún momento.
3. **Avísame** y subo el `.env` a los secrets de GitHub con `gh secret set -f .env`. Lo que manda
   es el token de la base; esto mantiene el respaldo al día.
4. Solo la primera vez: `configure-spotify-vault` guarda las claves de la app en el Vault. Lo
   ejecuto yo y no muestra nada.
5. Comprueba en *Playlists* que el aviso ha desaparecido.
