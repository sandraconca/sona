"""Mantenimiento semanal (lo ejecuta el workflow de backup).

1. VACUUM (ANALYZE) de las vistas materializadas de ``analytics``: los
   REFRESH CONCURRENTLY reescriben filas y dejan filas muertas; el
   autovacuum las limpia, pero una pasada semanal lo garantiza (es barata).
   Ojo: VACUUM deja ese espacio reutilizable, pero NO encoge los ficheros.
2. Registra el tamaño de la base, los 10 objetos más grandes y las filas
   muertas en ``db_size_log``; y, desde el 26/10, el tamaño de CADA vista de
   analytics (datos, índices, TOAST, filas) con su exceso frente a su tamaño
   compacto de referencia.
3. Devuelve si se supera el umbral (400 MB, el plan gratuito da 500) o si la
   hinchazón CRECE: el comando termina con error para que GitHub envíe el
   aviso por correo. Desde el 09/12/2026 una hinchazón estable no avisa: los
   ~27 MB de exceso llevaban 6 semanas iguales (el espacio muerto se reutiliza)
   y el correo llegaba cada domingo sin nada que hacer. La compactación NO es automática: se hace a mano
   con ``compact-analytics`` (ver docs/compactacion.md).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime

import psycopg
from psycopg.types.json import Jsonb

from .db import get_state, set_state

log = logging.getLogger(__name__)

SIZE_LIMIT_BYTES = 400 * 1024 * 1024
BASELINE_KEY = "analytics_compact_baseline"

# Hinchazón significativa (decisión del 26/10): una vista que pasa en un 30 %
# su tamaño compacto y en al menos 3 MB, o 15 MB de exceso entre todas.
VIEW_RATIO = 1.30
VIEW_MIN_EXCESS = 3 * 1024 * 1024
TOTAL_MIN_EXCESS = 15 * 1024 * 1024
MB = 1048576

# Aviso solo si crece (decisión del 09/12): el exceso total supera en 5 MB el
# mayor de las 4 medidas anteriores. Sin medidas previas, vale la regla de arriba.
GROWTH_MIN_EXCESS = 5 * 1024 * 1024
GROWTH_HISTORY = 4


def measure_views(conn: psycopg.Connection) -> dict[str, dict]:
    """Tamaño de cada vista de analytics: datos, índices, TOAST, filas (de ANALYZE) y filas muertas."""
    rows = conn.execute(
        """
        select c.relname, pg_relation_size(c.oid), pg_indexes_size(c.oid),
               coalesce(pg_total_relation_size(c.reltoastrelid), 0),
               greatest(c.reltuples, 0)::bigint, coalesce(s.n_dead_tup, 0)
          from pg_class c
          join pg_namespace n on n.oid = c.relnamespace
          left join pg_stat_all_tables s on s.relid = c.oid
         where n.nspname = 'analytics' and c.relkind = 'm'
         order by 1
        """).fetchall()
    return {name: {"heap": heap, "idx": idx, "toast": toast, "rows": n, "dead": dead}
            for name, heap, idx, toast, n, dead in rows}


def total_bytes(v: dict) -> int:
    return v["heap"] + v["idx"] + v["toast"]


@dataclass
class BloatReport:
    """Exceso de cada vista frente a su tamaño compacto de referencia."""
    views: dict[str, dict] = field(default_factory=dict)   # medida + expected + excess
    flagged: list[str] = field(default_factory=list)       # vistas hinchadas
    total_excess: int = 0

    previous_max: int | None = None                        # mayor exceso de las medidas anteriores

    @property
    def significant(self) -> bool:
        return bool(self.flagged) or self.total_excess >= TOTAL_MIN_EXCESS

    @property
    def growing(self) -> bool:
        """¿Hay que avisar? Solo si la hinchazón es significativa Y ha crecido."""
        if not self.significant:
            return False
        if self.previous_max is None:
            return True
        return self.total_excess - self.previous_max >= GROWTH_MIN_EXCESS


def assess(views: dict[str, dict], baseline: dict[str, float]) -> BloatReport:
    """Compara cada vista con su referencia (bytes por fila recién compactada).

    Función pura (probada en test_maintenance.py). Las vistas sin referencia,
    o sin filas, no se evalúan.
    """
    report = BloatReport()
    for name, v in views.items():
        per_row = baseline.get(name)
        item = dict(v, total=total_bytes(v), expected=None, excess=0)
        if per_row and v["rows"] > 0:
            expected = int(per_row * v["rows"])
            excess = max(item["total"] - expected, 0)
            item.update(expected=expected, excess=excess)
            report.total_excess += excess
            if excess >= VIEW_MIN_EXCESS and item["total"] >= VIEW_RATIO * expected:
                report.flagged.append(name)
        report.views[name] = item
    return report


def record_baseline(conn: psycopg.Connection, only: list[str] | None = None) -> dict:
    """Guarda los bytes por fila actuales como referencia compacta.

    Se llama justo después de compactar (``compact-analytics``) y, para una vista
    nueva, la primera vez que la ve el mantenimiento. ``only``: solo esas vistas.
    """
    state = get_state(conn, BASELINE_KEY) or {"views": {}}
    for name, v in measure_views(conn).items():
        if (only is None or name in only) and v["rows"] > 0:
            state["views"][name] = {"bytes_per_row": total_bytes(v) / v["rows"],
                                    "measured_at": datetime.now(UTC).isoformat()}
    set_state(conn, BASELINE_KEY, state)
    return state


def run_maintenance(conn: psycopg.Connection, limit_bytes: int = SIZE_LIMIT_BYTES) -> tuple[int, bool, BloatReport]:
    """Devuelve (bytes de la base, ¿supera el umbral?, informe de hinchazón)."""
    mvs = [r[0] for r in conn.execute(
        "select matviewname from pg_matviews where schemaname = 'analytics' order by 1").fetchall()]
    for mv in mvs:
        conn.execute(f"vacuum (analyze) analytics.{mv}")   # VACUUM no admite transacción: conexión en autocommit
    log.info("VACUUM (ANALYZE) de %d vistas de analytics.", len(mvs))

    db_bytes = conn.execute("select pg_database_size(current_database())").fetchone()[0]
    largest = [{"objeto": n, "bytes": b} for n, b in conn.execute(
        """
        select n.nspname || '.' || c.relname, pg_total_relation_size(c.oid)
          from pg_class c join pg_namespace n on n.oid = c.relnamespace
         where c.relkind in ('r', 'm') and n.nspname in ('public', 'analytics')
         order by 2 desc limit 10
        """).fetchall()]
    dead = {n: d for n, d in conn.execute(
        "select relname, n_dead_tup from pg_stat_user_tables where schemaname = 'analytics' order by 1").fetchall()}

    # Vistas nuevas (aún sin referencia): se toma la de ahora
    views = measure_views(conn)
    known = (get_state(conn, BASELINE_KEY) or {}).get("views", {})
    new = [n for n in views if n not in known]
    if new:
        record_baseline(conn, only=new)
        log.info("Referencia compacta nueva para: %s", ", ".join(new))
    baseline = {n: b["bytes_per_row"] for n, b in (get_state(conn, BASELINE_KEY) or {"views": {}})["views"].items()}
    report = assess(views, baseline)
    previous = [r[0] for r in conn.execute(
        """
        select (select coalesce(sum((v ->> 'excess')::bigint), 0) from jsonb_each(analytics_views) e(k, v))
          from db_size_log where analytics_views is not null order by measured_at desc limit %s
        """, (GROWTH_HISTORY,)).fetchall()]
    report.previous_max = max(previous) if previous else None

    conn.execute("insert into db_size_log (db_bytes, largest, dead_tuples, analytics_views) values (%s, %s, %s, %s)",
                 (db_bytes, Jsonb(largest), Jsonb(dead), Jsonb(report.views)))

    over = db_bytes > limit_bytes
    log.info("Tamaño de la base: %.0f MB (umbral %.0f MB).", db_bytes / MB, limit_bytes / MB)
    for item in largest:
        log.info("  %-40s %6.1f MB", item["objeto"], item["bytes"] / MB)
    log.info("Exceso de las vistas de analytics sobre su tamaño compacto: %.1f MB.", report.total_excess / MB)
    if over:
        log.error("La base supera el umbral de %.0f MB: toca compactar o limpiar.", limit_bytes / MB)
    if report.growing:
        log.error("La hinchazón de analytics crece (%.1f MB de exceso; antes, como mucho %.1f MB; vistas: %s). "
                  "Valorar una compactación manual: docs/compactacion.md.",
                  report.total_excess / MB, (report.previous_max or 0) / MB, ", ".join(report.flagged) or "repartida")
    elif report.significant:
        log.info("Hinchazón estable en analytics (%.1f MB; antes, hasta %.1f MB): sin aviso.",
                 report.total_excess / MB, (report.previous_max or 0) / MB)
    return db_bytes, over, report


def summary_markdown(db_bytes: int, over: bool, report: BloatReport) -> str:
    """Resumen para la página de la ejecución de GitHub (tabla por vista)."""
    lines = [f"### Tamaño de la base: {db_bytes / MB:.0f} MB de 500 MB "
             f"({'⚠️ supera' if over else 'por debajo de'} el umbral de 400 MB)", ""]
    state = ("⚠️ la hinchazón crece: valorar compactación manual" if report.growing
             else "hinchazón estable, sin aviso" if report.significant else "sin hinchazón significativa")
    lines += [f"**Vistas de analytics**: {report.total_excess / MB:.1f} MB de exceso sobre su tamaño compacto ({state}).", "",
              "| Vista | Total | Datos | Índices | TOAST | Filas | Muertas | Compacta | Exceso |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name, v in sorted(report.views.items(), key=lambda kv: -kv[1]["total"]):
        exp = f"{v['expected'] / MB:.1f}" if v["expected"] is not None else "—"
        flag = " ⚠️" if name in report.flagged else ""
        lines.append(f"| {name}{flag} | {v['total'] / MB:.1f} | {v['heap'] / MB:.1f} | {v['idx'] / MB:.1f} | "
                     f"{v['toast'] / MB:.1f} | {v['rows']} | {v['dead']} | {exp} | {v['excess'] / MB:.1f} |")
    return "\n".join(lines) + "\n"
