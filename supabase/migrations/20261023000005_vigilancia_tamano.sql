-- =====================================================================
-- Sona · Migración 0008 · Registro semanal del tamaño de la base
-- =====================================================================
-- Tabla nueva (no toca datos existentes). La rellena
-- `python -m sona_ingest maintenance`, que ejecuta el workflow semanal de
-- backup; si la base supera 400 MB el job falla para que llegue el aviso.
-- =====================================================================

create table db_size_log (
    measured_at  timestamptz primary key default now(),
    db_bytes     bigint      not null,
    largest      jsonb       not null,     -- [{"objeto": …, "bytes": …}, …] los 10 mayores
    dead_tuples  jsonb       not null      -- filas muertas por vista de analytics (hinchazón)
);
alter table db_size_log enable row level security;
