<p align="center">
  <img src="docs/brand/sona-logo/sona-icon.svg" alt="" width="64" height="64">
</p>

<h1 align="center">Sona</h1>

<p align="center">
  A personal listening dashboard: every song I've played since 2017, stored, enriched and turned into my own <i>Wrapped</i>, every day of the year.
</p>

<p align="center">
  <a href="https://sona-uigs.vercel.app"><b>Live demo</b></a> ·
  <a href="README.es.md">Leer en español</a>
</p>

<p align="center">
  <a href="https://sona-uigs.vercel.app"><img src="docs/media/resumen-2025.png" alt="Sona's summary screen for 2025: listening KPIs compared with 2024, the song of the year with its cover and monthly sparkline, and plays per month for 2025 vs 2024"></a>
</p>

## What it is

Spotify only tells you what you listened to once a year. **Sona** keeps the full history (**110,000+ plays since July 2017**), enriches it with artwork, genres and release dates, and shows it in a dashboard I built for myself:

- **Summary**: plays, minutes, artists and discoveries for any day, week, month or year, always compared fairly with the previous period *at the same point in time*; song of the month/year or obsession of the week; listening calendar.
- **Tops**: artists, albums and songs with movement (▲ ▼ = NEW) against the previous period, up to #50.
- **Clock**: radial clock and hour × weekday heatmap of the last 90 days.
- **Genres**: genre mix, microgenres, genres by time of day and a "river" of genres over the years.
- **Obsession**: the song, artist or album I'm looping right now, compared with my "typical obsession", plus history and records.
- **Discover**: new artists, which ones stuck, artists I'm missing, hidden gems.
- **Time travel**: on this day in past years, my musical eras, year cards and milestones.
- **Playlists**: monthly and per-era playlists saved to Spotify, only when I press the button.
- **Now playing** in the top bar.

The real app is private (it only lets me in). The **[live demo](https://sona-uigs.vercel.app)** is the same web app with my real data frozen on 31 Dec 2025, browsable from 2023, read-only and without login.

<p align="center">
  <img src="docs/media/resumen-tops.png" alt="Top artists, albums and songs of 2025 with artwork and ranking movement, and the year's listening calendar" width="49%">
  <img src="docs/media/movil-mes.jpeg" alt="Mobile view of October 2025: KPIs, song of the month and plays per day" width="24%">
  <img src="docs/media/movil-tops.jpeg" alt="Mobile view of the top artists of the month" width="24%">
</p>

## Architecture

```mermaid
flowchart LR
    LFM["Last.fm<br/>(scrobbles from Spotify)"] --> LB["ListenBrainz API"]
    CRON["Supabase Cron + pg_net<br/>every 15 min"] --> ING
    LB --> ING["Ingest service<br/>Python on Vercel"]
    ING <--> SP["Spotify Web API"]
    ING --> DB[("Supabase Postgres<br/>facts · dimensions<br/>materialized views")]
    GHA["GitHub Actions<br/>enrichment every 4 h<br/>weekly backup"] --> DB
    GHA <--> SP
    DB -- "owner-only api_* functions" --> WEB["Next.js web app<br/>Vercel"]
    WEB -- "now playing · save playlist<br/>(via pg_net)" --> DB
```

- **Ingestion** runs every 15 minutes: Supabase Cron calls a Python endpoint on Vercel, which reads new plays and loads them idempotently (unique key on timestamp + track, `ON CONFLICT DO NOTHING`).
- **Enrichment** runs every 4 hours in GitHub Actions: Spotify IDs, artist photos, covers, release dates, durations and Last.fm tags for genres, with a database cache so nothing is ever requested twice.
- **All the metrics live in SQL**: a star schema (`fact_scrobble`, `dim_track`, `dim_artist`, `dim_album`, genres) feeds 21 materialized views refreshed after each load, and 41 `api_*` functions return exactly what each screen needs. The web app only draws.
- **The web app never holds Spotify keys.** When it needs Spotify (now playing, saving a playlist) it asks the database, which calls the ingest service through `pg_net` with a secret from Supabase Vault.

## Stack

| Layer | Tools |
|---|---|
| Data & metrics | PostgreSQL on Supabase: materialized views, window functions, RLS, Vault, Cron, pg_net |
| Ingestion & enrichment | Python 3.12 (`requests`, `psycopg`), Vercel Functions, GitHub Actions |
| Web | Next.js 16 (App Router, Server Components, Cache Components), React 19, TypeScript, Tailwind CSS 4 |
| Charts | No chart library: SVG/HTML rendered on the server (`d3-shape` only for the genre river curves) |
| Auth & hosting | Supabase Auth (owner only), Vercel; installable on iPhone (PWA) |
| Tests | pytest (unit + integration against a throwaway Postgres in CI), Vitest |

Everything runs on free tiers: **0 € per month**.

## Challenges and decisions

- **Free-tier APIs that keep changing.** Spotify's Development Mode has no batch endpoints, no popularity and refresh tokens that expire after 6 months, so Sona caches every lookup and shares a daily request budget between enrichment, playlists and "now playing". In December 2026 Last.fm started requiring a paid subscription to read the API, so new plays now come from **ListenBrainz** (which imports the same scrobbles), with Spotify's recently-played as a cross-check that alerts me if plays go missing.
- **Fair comparisons.** "This week vs last week" compares up to the same day and hour; months use calendar arithmetic (31 March − 1 month = 28 February); daylight-saving days have 23 or 25 hours; all timestamps are UTC and converted to Europe/Madrid in the views. Each of these has its own test.
- **Speed on a free database.** Heavy aggregations are precomputed in materialized views, so every screen answers in a few hundred milliseconds; sections stream in independently with skeletons.
- **500 MB of storage.** A weekly job logs the size of every view and only raises an alert when bloat keeps *growing*; compaction is a documented manual procedure, never an automatic `VACUUM FULL`.
- **Security for a one-user app.** RLS on every table, a single allowed email checked inside every `api_*` function, secrets in Vault and GitHub/Vercel secrets, and a public repository with no personal data.
- **Accessible charts without a library.** Bars, radial clock, heatmaps and calendar are plain SVG/HTML with descriptive `aria-label`s, tooltips per bar and hidden tables for screen readers; rank changes use symbols and text, never colour alone. Dark mode first, with a full light theme.
- **A demo of a private app.** A manual workflow spins up a throwaway Postgres whose clock is set to 31 Dec 2025 with *libfaketime*, copies only the plays up to that date, and saves the answers of every `api_*` function for every day, week, month and year since 2023 (~13,300 answers, 7.4 MB compressed). The demo deployment reads that snapshot instead of a database. See [`docs/demo.md`](docs/demo.md).

## How I built it

I'm a data analyst in consulting (SQL, Python, Power BI) and I'm training in data engineering. Sona is how I practise it end to end, with data I care about: scheduled ingestion pipelines, a star schema, an analytics layer in SQL, monitoring and backups, and a web app, which was new territory for me.

I built it between October and December 2026 working with AI agents (Claude Code) as a pair programmer:

1. **I decide; the agent proposes and executes.** The product, the definition of every metric ("what counts as a discovery?") and the design are my decisions, written down in [`CLAUDE.md`](CLAUDE.md) and [`docs/proyecto.md`](docs/proyecto.md), which act as the project's memory. Before each phase or change, a short plan; code only after my OK.
2. **SQL first.** Every metric was first a query I validated against Last.fm's own charts, then a view, then a screen.
3. **Nothing ships unchecked.** Unit tests, integration tests against a disposable Postgres in CI, and a check of every screen in the browser before each change went live.

## Repository

```
ingest/              Python: ingestion, enrichment, maintenance, demo snapshot
supabase/migrations/ SQL: schema, views, api_* functions, RLS (numbered)
web/                 Next.js app (and web/demo-data, the demo snapshot)
docs/                Project documentation (in Spanish), design system, screenshots
.github/workflows/   Tests, enrichment, weekly backup, demo snapshot
```

## Running your own

Sona is built for one person, but you can run it with your own accounts (Last.fm or ListenBrainz, a Spotify developer app, a free Supabase project and Vercel): apply `supabase/migrations`, fill `.env` from `.env.example`, load your history with `python -m sona_ingest backfill`, and deploy `web` and `ingest` as two Vercel projects. The step-by-step notes are in [`docs/`](docs) (in Spanish), starting with [`docs/sincronizacion.md`](docs/sincronizacion.md).

## License

[The Unlicense](LICENSE): public domain. Take whatever is useful.
