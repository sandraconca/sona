-- =====================================================================
-- Sona · Migración 0027 · Vigilancia semanal del tamaño de cada vista
-- =====================================================================
-- Tras la compactación del 26/10 (297,4 → 247,5 MB) se vigila la hinchazón
-- de las vistas de analytics: el mantenimiento semanal guarda aquí, por vista,
-- datos, índices, TOAST, filas, filas muertas y el exceso frente a su tamaño
-- compacto de referencia (bytes por fila medidos justo tras compactar).
-- Columna nueva y opcional: las filas ya guardadas quedan con NULL. No toca datos.
-- =====================================================================

alter table db_size_log add column analytics_views jsonb;
comment on column db_size_log.analytics_views is
    'Por vista de analytics: heap, idx, toast, rows, dead, expected y excess en bytes (exceso frente a la referencia compacta).';
