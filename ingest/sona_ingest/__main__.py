"""Línea de comandos: ``python -m sona_ingest <comando>``.

Comandos:
  migrate      aplica las migraciones SQL pendientes
  backfill     carga todo el historial de Last.fm (reanudable); al acabar
               ejecuta un incremental y compara totales con Last.fm
  incremental  carga lo nuevo desde el último scrobble guardado
  check        compara el total cargado con el playcount de Last.fm
  spotify-auth obtiene el refresh token de Spotify y lo guarda en .env (una vez, en local)
"""

from __future__ import annotations

import argparse
import logging
import sys

from .config import db_url, require
from .db import connect, ingest_lock, migrate
from .jobs import check_counts, run_backfill, run_incremental
from .lastfm import LastfmClient

log = logging.getLogger("sona_ingest")


def _fmt(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _lastfm_client() -> LastfmClient:
    env = require("LASTFM_API_KEY", "LASTFM_USER")
    return LastfmClient(env["LASTFM_API_KEY"], env["LASTFM_USER"])


def _print_check(conn, client) -> None:
    c = check_counts(conn, client)
    log.info("Comprobación de totales:")
    log.info("  Scrobbles cargados en Supabase : %s", _fmt(c.loaded))
    log.info("  Playcount según Last.fm        : %s", _fmt(c.lastfm_playcount))
    log.info("  Diferencia (Last.fm − cargados): %s", _fmt(c.difference))
    if c.difference:
        log.info(
            "  Una diferencia pequeña es normal: Last.fm cuenta scrobbles repetidos en el mismo "
            "segundo (que aquí se guardan una vez) o que ha borrado/ocultado después."
        )


def main(argv: list[str] | None = None) -> int:
    # En Windows, si la salida se redirige (a un fichero o a otra herramienta),
    # Python usa cp1252 y fallaría con caracteres como «→». Forzamos UTF-8.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(prog="sona_ingest", description="Ingesta de Sona (Last.fm → Supabase)")
    parser.add_argument("command", choices=["migrate", "backfill", "incremental", "check", "spotify-auth"])
    parser.add_argument("-v", "--verbose", action="store_true", help="más detalle (cada página)")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )
    # urllib3/requests escriben las URLs (¡con la API key!) en nivel DEBUG.
    logging.getLogger("urllib3").setLevel(logging.WARNING)

    if args.command == "spotify-auth":  # no necesita base de datos
        from .spotify_auth import run_spotify_auth
        run_spotify_auth()
        return 0

    with connect(db_url()) as conn:
        if args.command == "migrate":
            applied = migrate(conn)
            log.info("Migraciones aplicadas: %s", ", ".join(applied) if applied else "ninguna (todo al día)")
            return 0

        client = _lastfm_client()

        if args.command == "check":
            _print_check(conn, client)
            return 0

        with ingest_lock(conn) as got_lock:
            if not got_lock:
                log.warning("Hay otra ingesta en marcha (backfill o incremental). Salgo sin hacer nada.")
                return 0

            if args.command == "incremental":
                run_incremental(conn, client)
                return 0

            # backfill
            try:
                completed = run_backfill(conn, client)
            except KeyboardInterrupt:
                return 130
            if completed:
                log.info("Recogiendo lo escuchado durante el backfill…")
                run_incremental(conn, client)
                _print_check(conn, client)
            return 0


if __name__ == "__main__":
    sys.exit(main())
