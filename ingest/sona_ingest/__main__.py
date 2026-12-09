"""Línea de comandos: ``python -m sona_ingest <comando>``.

Comandos:
  migrate         aplica las migraciones SQL pendientes
  backfill        carga todo el historial de Last.fm (reanudable); al acabar
                  ejecuta un incremental y compara totales con Last.fm
  incremental     carga lo nuevo desde el último scrobble guardado
  sync            carga escuchas (ListenBrainz, Spotify o Last.fm) y actualiza estadísticas
  use-listenbrainz  las escuchas salen de ListenBrainz (--user …): sin --apply solo simula;
                  con --apply copia en data/copias/ las posteriores al corte y las sustituye
  report-listens  vigilancia con ListenBrainz: escuchas por día, retraso y lo que solo vio Spotify
  use-spotify     las escuchas pasan a salir de Spotify (corte: último scrobble)
  report-spotify  vigilancia: escuchas por día, posibles huecos y total desde el corte
  check           compara el total cargado con el playcount de Last.fm
  spotify-auth    obtiene el refresh token de Spotify y lo guarda en .env (una vez, en local)
  enrich          enriquecimiento progresivo (Spotify y/o tags de Last.fm)
                    --source spotify|lastfm|all   (por defecto all)
                    --max-searches N              búsquedas de Spotify en esta ejecución
                                                  (además del presupuesto diario compartido de 690)
                    --max-requests N              peticiones a Spotify en total (por defecto 2000)
                    --max-minutes M               tiempo máximo por fuente
  load-corrections carga ingest/correcciones.csv (también se hace solo al empezar enrich)
  renormalize     recalcula name_match tras cambiar las reglas de normalización
  rebuild-genres  recalcula los géneros tras editar tags_excluidos.txt / tags_sinonimos.txt
  report-tags     escribe docs/informes/tags.md con los 150 géneros con más escuchas
  report-macros   escribe docs/informes/macrogeneros.md (reparto por macrogénero y revisión)
  load-history    carga el historial ampliado de Spotify (data/spotify_history/) en fact_stream
  match-history   cruza fact_stream con los scrobbles (history_match); no toca dim_track
  report-history  escribe docs/informes/historial.md
  apply-history   asigna a dim_track los IDs de Spotify del historial (history / history_name)
  refresh-analytics  recalcula grupos de álbum y refresca las vistas de analytics (Fase 3)
  bench-analytics    mide las funciones de analytics y valida contra Last.fm (docs/informes/fase3.md)
  maintenance     VACUUM de analytics y registro del tamaño de la base y de cada vista; error si
                  supera 400 MB o si la hinchazón de analytics crece (5 MB sobre las 4 medidas anteriores)
  compact-analytics  compactación MANUAL de vistas de analytics (docs/compactacion.md): sin
                  --apply solo estima; con --apply --backup-checked compacta las de --views
  compact-baseline   guarda el tamaño actual de cada vista como referencia compacta (tras compactar)
  configure-spotify-vault  guarda en el Vault de Supabase las claves de la app de Spotify del .env
                  (las usa el servicio de ingesta para crear playlists; no se muestran)
  freeze-obsessions  congela las «Obsesiones mensuales» de los meses cerrados hace ≥ 72 h
  derive-image-sizes  verifica el patrón de URLs de imagen y deriva los tamaños que falten
  recent-played   captura recently-played de Spotify, calibra, empareja y asigna IDs (1 GET;
                  el cron lo hace dentro de enrich)
  report-recent   % de scrobbles emparejados con recently-played desde --since (AAAA-MM-DD)
  status          estado de la cola de enriquecimiento
  spotify-pause   pausa Spotify para todas las ejecuciones (--reason "…")
  spotify-resume  quita la pausa y el bloqueo de Spotify
"""

from __future__ import annotations

import argparse
from datetime import datetime
import logging
import sys

from .config import REPO_ROOT, db_url, require
from .db import ENRICH_LASTFM_LOCK_ID, ENRICH_SPOTIFY_LOCK_ID, connect, ingest_lock, migrate
from .jobs import check_counts, run_backfill, run_incremental
from .lastfm import LastfmClient

log = logging.getLogger("sona_ingest")

COMMANDS = ["migrate", "backfill", "incremental", "sync", "check", "spotify-auth",
            "enrich", "rebuild-genres", "report-tags", "status", "spotify-pause", "spotify-resume",
            "load-corrections", "renormalize", "report-macros", "load-history", "match-history", "report-history", "apply-history",
            "refresh-analytics", "bench-analytics", "maintenance", "compact-analytics", "compact-baseline", "configure-spotify-vault", "freeze-obsessions",
            "derive-image-sizes", "recent-played", "report-recent", "use-spotify", "report-spotify",
            "use-listenbrainz", "report-listens"]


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


def _print_status(conn) -> None:
    from .enrich import queue_summary, spotify_blocked_until

    log.info("Cola de enriquecimiento (fuente · entidad · estado · nº):")
    for source, entity, status, n in queue_summary(conn):
        log.info("  %-8s %-7s %-10s %s", source, entity, status, _fmt(n))
    until = spotify_blocked_until(conn)
    if until:
        log.info("Spotify bloqueado hasta %s.", until.astimezone().strftime("%d/%m/%Y %H:%M"))
    from datetime import UTC, datetime

    from .db import get_state
    from .enrich import SEARCH_DAILY_LIMIT, SEARCH_WINDOW, SPOTIFY_PAUSE_KEY
    pause = get_state(conn, SPOTIFY_PAUSE_KEY)
    if pause:
        log.info("Spotify en pausa: %s", pause.get("reason"))
    from .enrich import GET_BUDGET_KEY, GET_DAILY_LIMIT, SEARCH_BUDGET_KEY, budget_status
    for label, key, limit in (("Búsquedas", SEARCH_BUDGET_KEY, SEARCH_DAILY_LIMIT),
                              ("GET", GET_BUDGET_KEY, GET_DAILY_LIMIT)):
        used, start = budget_status(conn, key)
        if start and start + SEARCH_WINDOW > datetime.now(UTC):
            log.info("%s de Spotify: %d de %d usadas en la ventana que acaba el %s.", label, used, limit,
                     (start + SEARCH_WINDOW).astimezone().strftime("%d/%m %H:%M"))
        else:
            log.info("%s de Spotify: ventana nueva (%d disponibles).", label, limit)


def _madrid(dt) -> str:
    from zoneinfo import ZoneInfo
    return dt.astimezone(ZoneInfo("Europe/Madrid")).strftime("%d/%m %H:%M") if dt else "—"


def _use_listenbrainz(conn, args) -> int:
    from datetime import UTC, datetime

    from .analytics import refresh
    from .listenbrainz import ListenBrainzClient, switch
    from .sources import source_state

    user = args.user or source_state(conn).get("user")
    if not user:
        log.error("Indica el usuario: use-listenbrainz --user <usuario>")
        return 1
    with ingest_lock(conn) as got:
        if not got:
            log.warning("Hay una ingesta en marcha: inténtalo de nuevo en un minuto.")
            return 1
        path = REPO_ROOT / "data" / "copias" / f"escuchas-antes-de-listenbrainz-{datetime.now(UTC):%Y%m%dT%H%M}.json"
        st = switch(conn, ListenBrainzClient(user), args.apply, path if args.apply else None)
        log.info("%s · corte %s (hora de Madrid)", "CAMBIO HECHO" if args.apply else "SIMULACIÓN (no cambia nada)",
                 _madrid(st["since"]))
        log.info("  Escuchas posteriores al corte que salen : %s", _fmt(st["borradas"]))
        log.info("  Escuchas de ListenBrainz que entran     : %s (de %s a %s; %d ignoradas)", _fmt(st["cargadas"]),
                 _madrid(st["primera"]), _madrid(st["ultima"]), st["ignoradas"])
        log.info("  Nuevas: %d artistas, %d álbumes, %d pistas", st["nuevas"]["artistas"], st["nuevas"]["albumes"],
                 st["nuevas"]["pistas"])
        for name in st["pistas_sin_escuchas"]:
            log.info("  Pista que se queda sin escuchas: %s", name)
        if args.apply:
            log.info("  Copia de lo sustituido (%d escuchas): %s", st["copia"], path)
            refresh(conn)
            log.info("Estadísticas recalculadas.")
    return 0


def _report_listens(conn) -> None:
    from .listenbrainz import report

    r = report(conn)
    state, health = r["state"] or {}, r["health"] or {}
    log.info("Escuchas desde ListenBrainz a partir de %s (hora de Madrid):", _madrid(r["since"]))
    for day, n in r["por_dia"]:
        log.info("  %s  %s", day.strftime("%d/%m/%Y"), _fmt(n))
    latest = state.get("latest_listen_at")
    log.info("Última escucha recibida: %s · última lectura: %s",
             _madrid(datetime.fromisoformat(latest)) if latest else "—",
             _madrid(datetime.fromisoformat(state["last_run_at"])) if state.get("last_run_at") else "—")
    log.info("Lecturas: %s · con error: %s%s", _fmt(r["ejecuciones"]), r["errores"],
             f" (la última, {_madrid(r['ultimo_error'][0])}: {r['ultimo_error'][1]})" if r["ultimo_error"] else "")
    log.info("Aviso de retraso: %s · Spotify (reserva): %s",
             "ACTIVO" if health.get("alert") else "no", health.get("spotify") or "—")
    log.info("Spotify ha capturado %s escuchas desde el corte; %s coinciden con ListenBrainz.",
             _fmt(r["spotify"]), _fmt(r["spotify_emparejadas"]))
    if r["solo_spotify"]:
        log.info("Solo en Spotify (escuchas cortas que Last.fm no cuenta, o pérdidas):")
        for start, name in r["solo_spotify"][-30:]:
            log.info("  %s  %s", _madrid(start), name)
    log.info("Total en Sona: %s", _fmt(r["total"]))


def _enrich(conn, args) -> int:
    """Devuelve 0 si todo fue bien, 1 si alguna fuente se paró por un error general.
    Si falla una fuente, la otra se ejecuta igualmente."""
    from .enrich import Limits, TooManyErrors, make_spotify_client, run_lastfm, run_spotify
    from .spotify import SpotifyAuthError, SpotifyFatalError

    from .sources import LASTFM, current_source

    exit_code = 0

    if args.source in ("spotify", "all"):
        with ingest_lock(conn, ENRICH_SPOTIFY_LOCK_ID) as got:
            if not got:
                log.warning("Ya hay un enriquecimiento de Spotify en marcha. Me lo salto.")
            else:
                env = require("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET", "SPOTIFY_REFRESH_TOKEN")
                limits = Limits(max_requests=args.max_requests, max_minutes=args.max_minutes,
                                max_searches=args.max_searches, max_gets=args.max_gets)
                try:
                    c = run_spotify(
                        conn,
                        lambda: make_spotify_client(conn, env["SPOTIFY_CLIENT_ID"], env["SPOTIFY_CLIENT_SECRET"],
                                                    env["SPOTIFY_REFRESH_TOKEN"]),
                        limits,
                    )
                    log.info("Spotify: %d peticiones · %d búsquedas (%d aciertos validados por ID, %d 2ª de dúo) · "
                             "%d GET (%d pistas, %d artistas) · %d enriquecidos · %d sin coincidencia · %d errores",
                             c["requests"], c["searches"], c["search_hits"], c["duo_searches"], c["gets"],
                             c["track_gets"], c["artist_gets"], c["done"], c["not_found"], c["error"])
                except (SpotifyFatalError, SpotifyAuthError, TooManyErrors) as exc:
                    log.error("Spotify se ha parado: %s", exc)
                    exit_code = 1

    if args.source == "all" and current_source(conn) != LASTFM:
        # Last.fm responde «Pro Required»: sus tareas quedan pendientes, sin gastar reintentos
        log.info("Last.fm: sin acceso a su API; los tags de artistas nuevos quedan pendientes.")
    elif args.source in ("lastfm", "all"):
        with ingest_lock(conn, ENRICH_LASTFM_LOCK_ID) as got:
            if not got:
                log.warning("Ya hay un enriquecimiento de Last.fm en marcha. Me lo salto.")
            else:
                try:
                    c = run_lastfm(conn, _lastfm_client(), Limits(max_minutes=args.max_minutes))
                    log.info("Last.fm: %d artistas con tags · %d no encontrados · %d errores",
                             c["done"], c["not_found"], c["error"])
                except TooManyErrors as exc:
                    log.error("Last.fm se ha parado: %s", exc)
                    exit_code = 1
    return exit_code


def main(argv: list[str] | None = None) -> int:
    # En Windows, si la salida se redirige (a un fichero o a otra herramienta),
    # Python usa cp1252 y fallaría con caracteres como «→». Forzamos UTF-8.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(prog="sona_ingest", description="Ingesta de Sona (Last.fm → Supabase)")
    parser.add_argument("command", choices=COMMANDS)
    parser.add_argument("-v", "--verbose", action="store_true", help="más detalle")
    parser.add_argument("--source", choices=["spotify", "lastfm", "all"], default="all",
                        help="enrich: qué fuente usar (por defecto, las dos)")
    parser.add_argument("--max-requests", type=int, default=2000,
                        help="enrich: máximo de peticiones a Spotify en esta ejecución (por defecto 2000)")
    parser.add_argument("--max-searches", type=int, default=None,
                        help="enrich: máximo de búsquedas de Spotify en esta ejecución")
    parser.add_argument("--max-gets", type=int, default=None,
                        help="enrich: máximo de GET (/tracks + /artists) en esta ejecución")
    parser.add_argument("--max-minutes", type=float, default=None,
                        help="enrich: minutos máximos por fuente (por defecto, sin límite)")
    parser.add_argument("--reason", default="pausa manual", help="spotify-pause: motivo")
    parser.add_argument("--since", default="2026-10-24", help="report-recent: desde qué día (hora de Madrid)")
    parser.add_argument("--views", default=None,
                        help="compact-analytics: vistas separadas por comas (por defecto, todas las de analytics)")
    parser.add_argument("--apply", action="store_true",
                        help="compact-analytics / use-listenbrainz: hacerlo de verdad (si no, solo estima)")
    parser.add_argument("--user", default=None, help="use-listenbrainz: usuario de ListenBrainz")
    parser.add_argument("--backup-checked", action="store_true",
                        help="compact-analytics --apply: confirmo que hay una copia reciente comprobada")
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
        if args.command == "sync":
            from .sync import run_sync
            result = run_sync(conn, _lastfm_client)
            log.info("Sincronización: %s", result)
            return 0 if result["status"] == "ok" else 1

        if args.command == "use-spotify":
            from .spotify_listens import use_spotify
            with ingest_lock(conn) as got:
                if not got:
                    log.warning("Hay una ingesta en marcha: inténtalo de nuevo en un minuto.")
                    return 1
                log.info("Las escuchas salen de Spotify desde %s (UTC).", use_spotify(conn).isoformat())
            return 0

        if args.command == "use-listenbrainz":
            return _use_listenbrainz(conn, args)

        if args.command == "report-listens":
            _report_listens(conn)
            return 0

        if args.command == "report-spotify":
            from .spotify_listens import report
            r = report(conn)
            log.info("Escuchas desde Spotify a partir de %s (UTC):", r["since"].strftime("%d/%m/%Y %H:%M"))
            for day, n in r["por_dia"]:
                log.info("  %s  %s", day.strftime("%d/%m/%Y"), _fmt(n))
            log.info("Capturas: %s · posibles huecos (50 nuevas de golpe): %s · mayor espera: %s · errores: %s",
                     _fmt(r["capturas"]), r["posibles_huecos"], r["mayor_espera"], r["errores"])
            log.info("Capturadas sin cargar: %s", r["sin_cargar"])
            log.info("Total en Sona: %s. Compáralo con «Scrobbles» de tu perfil de Last.fm "
                     "(el 26/11/2026 coincidían: 111.728).", _fmt(r["total"]))
            return 0

        if args.command == "migrate":
            applied = migrate(conn)
            log.info("Migraciones aplicadas: %s", ", ".join(applied) if applied else "ninguna (todo al día)")
            return 0

        if args.command in ("spotify-pause", "spotify-resume"):
            from .db import set_state
            from .enrich import SPOTIFY_BLOCK_KEY, SPOTIFY_PAUSE_KEY
            if args.command == "spotify-pause":
                set_state(conn, SPOTIFY_PAUSE_KEY, {"reason": args.reason})
                log.info("Spotify en pausa: %s", args.reason)
            else:
                conn.execute("delete from ingest_state where key in (%s, %s)", (SPOTIFY_PAUSE_KEY, SPOTIFY_BLOCK_KEY))
                log.info("Spotify reanudado (sin pausa ni bloqueo).")
            return 0

        if args.command == "status":
            _print_status(conn)
            return 0

        if args.command == "rebuild-genres":
            from .macro import MACRO_ORDER, NO_GENRE, rebuild_macros
            from .tags import load_exclusions, load_synonyms, rebuild_genres
            log.info("Géneros de Last.fm recalculados: %d relaciones artista–género.",
                     rebuild_genres(conn, load_exclusions(), load_synonyms()))
            per_macro = rebuild_macros(conn)
            log.info("Macrogénero principal por artista:")
            for macro in MACRO_ORDER + [NO_GENRE]:
                log.info("  %-34s %s artistas", macro, _fmt(per_macro.get(macro, 0)))
            return 0

        if args.command == "load-history":
            from .history import load_history
            for k, v in load_history(conn).items():
                log.info("  %-36s %s", k, _fmt(v))
            return 0

        if args.command == "match-history":
            from .history import match_history
            for k, v in sorted(match_history(conn).items()):
                log.info("  %-36s %s", k, _fmt(v))
            return 0

        if args.command == "derive-image-sizes":
            from .analytics import refresh
            from .images import derive_image_sizes
            for k, v in derive_image_sizes(conn).items():
                log.info("  %-40s %s", k, _fmt(v))
            refresh(conn)
            return 0

        if args.command == "recent-played":
            from .enrich import make_spotify_client, run_recent_only
            env = require("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET", "SPOTIFY_REFRESH_TOKEN")
            with ingest_lock(conn, ENRICH_SPOTIFY_LOCK_ID) as got:
                if not got:
                    log.warning("Ya hay un enriquecimiento de Spotify en marcha. Me lo salto.")
                    return 0
                run_recent_only(conn, lambda: make_spotify_client(
                    conn, env["SPOTIFY_CLIENT_ID"], env["SPOTIFY_CLIENT_SECRET"], env["SPOTIFY_REFRESH_TOKEN"]))
            return 0

        if args.command == "report-recent":
            from datetime import datetime
            from zoneinfo import ZoneInfo

            from .recent import coverage
            since = datetime.fromisoformat(args.since).replace(tzinfo=ZoneInfo("Europe/Madrid"))
            c = coverage(conn, since)
            log.info("Desde %s: %s scrobbles · %s emparejados con recently-played (%s %%) · "
                     "%s llamadas, %s con las 50 completas (posible hueco)",
                     args.since, _fmt(c["scrobbles"]), _fmt(c["emparejados"]), c["pct"],
                     c["llamadas"], c["llamadas_con_50"])
            log.info("Calibración: %s", c["calibracion"])
            return 0

        if args.command == "maintenance":
            import os

            from .maintenance import run_maintenance
            from .maintenance import summary_markdown
            db_bytes, over, bloat = run_maintenance(conn)
            summary = os.environ.get("GITHUB_STEP_SUMMARY")
            if summary:   # resumen visible en la página de la ejecución de GitHub
                with open(summary, "a", encoding="utf-8") as fh:
                    fh.write(summary_markdown(db_bytes, over, bloat))
            # Un error hace que GitHub envíe el aviso por correo
            return 1 if over or bloat.growing else 0

        if args.command == "configure-spotify-vault":
            env = require("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET")
            with conn.transaction():
                for name, value in (("spotify_client_id", env["SPOTIFY_CLIENT_ID"]),
                                    ("spotify_client_secret", env["SPOTIFY_CLIENT_SECRET"])):
                    row = conn.execute("select id from vault.secrets where name = %s", (name,)).fetchone()
                    if row:
                        conn.execute("select vault.update_secret(%s, %s)", (row[0], value))
                    else:
                        conn.execute("select vault.create_secret(%s, %s)", (value, name))
            log.info("Claves de la app de Spotify guardadas en el Vault (no se muestran).")
            return 0

        if args.command == "freeze-obsessions":
            from .sync import freeze_months
            log.info("Meses congelados: %d", freeze_months(conn))
            return 0

        if args.command == "compact-baseline":
            from .maintenance import record_baseline
            state = record_baseline(conn)
            log.info("Referencia compacta guardada para %d vistas.", len(state["views"]))
            return 0

        if args.command == "compact-analytics":
            from .compact import apply, estimate
            views = [v.strip() for v in args.views.split(",")] if args.views else [r[0] for r in conn.execute(
                "select matviewname from pg_matviews where schemaname = 'analytics' order by 1").fetchall()]
            if not args.apply:
                worth = []
                for e in estimate(conn, views):
                    log.info("  %-24s ahora %6.1f MB · compacta %6.1f MB · recuperable %6.1f MB%s",
                             e["view"], e["now"] / 1048576, e["compact"] / 1048576, e["gain"] / 1048576,
                             "  <- merece la pena" if e["worth"] else "")
                    if e["worth"]:
                        worth.append(e["view"])
                log.info("Sugerencia: %s", f"--views {','.join(worth)}" if worth else "nada que compactar")
                return 0
            if not args.backup_checked:
                log.error("Antes de compactar: copia reciente comprobada (docs/compactacion.md, paso 1) y --backup-checked.")
                return 2
            if not args.views:
                log.error("Con --apply hay que decir qué vistas (--views): las que sugiera la estimación.")
                return 2
            r = apply(conn, views)
            log.info("Base: %.1f → %.1f MB · operación completa en %.1f s",
                     r["db_before"] / 1048576, r["db_after"] / 1048576, r["seconds"])
            return 0

        if args.command == "refresh-analytics":
            from .analytics import refresh
            refresh(conn)
            return 0

        if args.command == "bench-analytics":
            from .analytics import bench
            path = REPO_ROOT / "docs" / "informes" / "fase3.md"
            bench(conn, _lastfm_client(), path)
            log.info("Informe escrito en %s", path.relative_to(REPO_ROOT))
            return 0

        if args.command == "apply-history":
            from .history import apply_history_ids
            for k, v in sorted(apply_history_ids(conn).items()):
                log.info("  %-36s %s", k, _fmt(v))
            return 0

        if args.command == "report-history":
            from .history import write_history_report
            path = REPO_ROOT / "docs" / "informes" / "historial.md"
            write_history_report(conn, path)
            log.info("Informe escrito en %s", path.relative_to(REPO_ROOT))
            return 0

        if args.command == "report-macros":
            from .macro import write_macro_report
            path = REPO_ROOT / "docs" / "informes" / "macrogeneros.md"
            write_macro_report(conn, path)
            log.info("Informe escrito en %s", path.relative_to(REPO_ROOT))
            return 0

        if args.command == "report-tags":
            from .tags import load_exclusions, load_synonyms, write_genres_report
            path = REPO_ROOT / "docs" / "informes" / "tags.md"
            n = write_genres_report(conn, path, load_exclusions(), load_synonyms())
            log.info("Informe con %d géneros escrito en %s", n, path.relative_to(REPO_ROOT))
            return 0

        if args.command == "load-corrections":
            from .enrich import load_corrections
            r = load_corrections(conn)
            log.info("Correcciones: %d cargadas · %d entidades vuelven a la cola · %d filas con problemas",
                     r.loaded, r.changed, len(r.unresolved))
            return 0 if not r.unresolved else 1

        if args.command == "renormalize":
            from .enrich import renormalize_names
            log.info("name_match recalculado en %d filas.", renormalize_names(conn))
            return 0

        if args.command == "enrich":
            try:
                code = _enrich(conn, args)
            except KeyboardInterrupt:
                log.warning("Interrumpido. Lo hecho queda guardado; relanza para continuar.")
                return 130
            _print_status(conn)
            return code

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
