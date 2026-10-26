"""Activa el cron solo después de probar el endpoint desplegado.

Uso desde ingest/: python -m sona_ingest.configure_cron --url https://.../api/sync
No imprime secretos ni los incrusta en el SQL del job. La API de la web no
tiene permiso sobre Vault, cron ni las colas HTTP.
"""

import argparse
from urllib.parse import urlsplit

import requests

from .config import db_url, require
from .db import connect

JOB_NAME = "sona-sync"
SCHEDULE = "*/15 * * * *"
COMMAND = """
select net.http_post(
    url := (select decrypted_secret from vault.decrypted_secrets where name = 'sona_sync_url'),
    headers := jsonb_build_object(
        'Content-Type', 'application/json',
        'Authorization', 'Bearer ' || (select decrypted_secret from vault.decrypted_secrets where name = 'sona_sync_token')
    ),
    body := '{}'::jsonb,
    timeout_milliseconds := 300000
);
"""


def validate_url(url: str) -> None:
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment or parsed.path != "/api/sync"):
        raise ValueError("Usa la URL HTTPS de producción terminada en /api/sync, sin parámetros.")


def configure(conn, url: str, secret: str) -> int:
    validate_url(url)
    if len(secret) < 32:
        raise ValueError("CRON_SECRET debe tener al menos 32 caracteres aleatorios.")
    with conn.transaction():
        conn.execute("create extension if not exists pg_cron")
        conn.execute("create extension if not exists pg_net with schema extensions")
        conn.execute("create extension if not exists supabase_vault with schema vault")
        # Las colas pueden contener temporalmente el bearer descifrado.
        conn.execute("revoke all on schema net, cron, vault from public, anon, authenticated")
        for name, value in (("sona_sync_url", url), ("sona_sync_token", secret)):
            row = conn.execute("select id from vault.secrets where name = %s", (name,)).fetchone()
            if row:
                conn.execute("select vault.update_secret(%s, %s)", (row[0], value))
            else:
                conn.execute("select vault.create_secret(%s, %s)", (value, name))
        # El nombre hace que repetir la configuración actualice el mismo job.
        job_id = conn.execute("select cron.schedule(%s, %s, %s)", (JOB_NAME, SCHEDULE, COMMAND)).fetchone()[0]
        conn.execute("select cron.schedule(%s, %s, %s)", (
            "sona-sync-log-retention", "23 4 * * *",
            "delete from cron.job_run_details where jobid in "
            "(select jobid from cron.job where jobname in ('sona-sync', 'sona-sync-log-retention')) "
            "and end_time < now() - interval '14 days'",
        ))
    return job_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    args = parser.parse_args()
    validate_url(args.url)
    secret = require("CRON_SECRET")["CRON_SECRET"]
    if len(secret) < 32:
        raise SystemExit("CRON_SECRET debe tener al menos 32 caracteres aleatorios.")
    # Comprobar ANTES de activar: detecta auth, protección de Vercel, dependencias
    # ausentes o fallos de conexión. No se desactiva el respaldo de GitHub aquí.
    try:
        response = requests.post(args.url, headers={"Authorization": f"Bearer {secret}"},
                                 json={}, timeout=310, allow_redirects=False)
        if response.status_code != 200 or response.json().get("status") != "ok":
            raise ValueError("El endpoint no confirmó una sincronización correcta.")
    except (requests.RequestException, ValueError):
        raise SystemExit("No se activó el cron: el endpoint no está operativo. Revisa el despliegue y sus variables.") from None
    with connect(db_url()) as conn:
        job_id = configure(conn, args.url, secret)
    print(f"Cron {job_id} activo cada 15 minutos. Verifica también una ejecución programada y su respuesta HTTP.")


if __name__ == "__main__":
    main()
