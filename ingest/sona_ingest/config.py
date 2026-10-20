"""Lectura de la configuración (variables de entorno / fichero .env)."""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

# Raíz del repo: .../sona/ingest/sona_ingest/config.py → parents[2] = .../sona
REPO_ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS_DIR = REPO_ROOT / "supabase" / "migrations"

# En local se lee el .env de la raíz. En GitHub Actions no hay .env: las
# variables llegan como secrets y load_dotenv no pisa las que ya existen.
load_dotenv(REPO_ROOT / ".env", encoding="utf-8-sig")


class ConfigError(SystemExit):
    """Falta configuración: se termina con un mensaje claro (sin traza)."""


def require(*names: str) -> dict[str, str]:
    """Devuelve las variables pedidas o termina indicando cuáles faltan."""
    values = {n: os.environ.get(n, "").strip() for n in names}
    missing = [n for n, v in values.items() if not v]
    if missing:
        raise ConfigError(
            "Faltan variables de entorno: " + ", ".join(missing)
            + ". Revisa el fichero .env (local) o los secrets de GitHub."
        )
    return values


def db_url() -> str:
    """URL de Postgres, comprobando que es la del Session pooler.

    La carga usa tablas temporales y bloqueos de sesión, que solo funcionan
    si toda la ejecución usa la misma conexión. El Transaction pooler
    (puerto 6543) puede cambiar de conexión entre transacciones.
    """
    url = require("SUPABASE_DB_URL")["SUPABASE_DB_URL"]
    parts = urlsplit(url)
    if parts.hostname and parts.hostname.endswith("pooler.supabase.com") and parts.port != 5432:
        raise ConfigError(
            "SUPABASE_DB_URL apunta al Transaction pooler (puerto "
            f"{parts.port}). Usa la cadena del Session pooler (puerto 5432)."
        )
    return url
