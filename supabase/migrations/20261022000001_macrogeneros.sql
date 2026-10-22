-- =====================================================================
-- Sona · Migración 0003 · Macrogéneros (Fase 2)
-- =====================================================================
-- Solo AÑADE tablas. Las rellena `python -m sona_ingest rebuild-genres`
-- (ingest/sona_ingest/macro.py) y las usarán las vistas de la Fase 3.
-- =====================================================================

-- Los 12 macrogéneros + "Sin género", con su orden de visualización
-- (que también sirve de desempate al elegir el principal de un artista).
create table macro_genre (
    macro       text     primary key,
    sort_order  smallint not null unique
);

insert into macro_genre (macro, sort_order) values
    ('Pop', 1),
    ('Indie y alternativa', 2),
    ('Rock y punk', 3),
    ('Electrónica y baile', 4),
    ('Hip hop y rap', 5),
    ('R&B, soul y jazz', 6),
    ('Folk, country y cantautor', 7),
    ('Latina, urbana y flamenco', 8),
    ('Ambient, experimental y clásica', 9),
    ('Bandas sonoras y musicales', 10),
    ('Reggae y músicas del mundo', 11),
    ('Otros', 12),
    ('Sin género', 13);

-- Macrogénero de cada género (de ingest/generos_macro.csv o por palabras clave).
-- generic = cuenta la mitad al elegir el principal de un artista.
create table genre_macro (
    genre_key  bigint  primary key references dim_genre (genre_key) on delete cascade,
    macro      text    not null references macro_genre (macro),
    generic    boolean not null default false
);
create index genre_macro_macro_idx on genre_macro (macro);

-- Macrogénero PRINCIPAL de cada artista (uno solo). Cada escucha cuenta en
-- el macrogénero principal de su artista.
create table artist_macro_genre (
    artist_key  bigint  primary key references dim_artist (artist_key),
    macro       text    not null references macro_genre (macro),
    score       numeric               -- suma de pesos ganadora; nulo en "Sin género"
);
create index artist_macro_genre_macro_idx on artist_macro_genre (macro);

alter table macro_genre         enable row level security;
alter table genre_macro         enable row level security;
alter table artist_macro_genre  enable row level security;
