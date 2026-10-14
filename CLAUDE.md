# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Running the app

- Backend: Python + Flask. Database: SQLite (plain file at `data/radiocalico.db`) for bare-metal and the Docker `dev` target; the Docker prod stack uses PostgreSQL instead — see Docker section.
- `package.json` lives in `app/`, not the repo root — always `cd app` first, or `npm start` fails with `ENOENT ... package.json`.
- `npm start` (from `app/`) runs `.venv/bin/python app.py` — this is the standard entry point even though the backend is Flask, not Node.
- If `app/.venv` doesn't exist yet, create it and install deps from `app/requirements.txt` (just `flask`) before `npm start` will work.
- The dev server listens on `0.0.0.0:5000` with `debug=True` (set in `app.py`'s `__main__` block).
- `DB_PATH` env var overrides the SQLite file location; otherwise it resolves to `<repo>/data/radiocalico.db` relative to `app.py`, and `init_db()` creates the file/tables automatically on import (runs at module load, not just under `__main__`).
- Backend tests: `cd app && .venv/bin/python -m pytest` (needs `pytest` from `app/requirements-dev.txt`, installed separately from the runtime `requirements.txt`).
- Frontend tests: `cd app && npx jest` (needs `npm install` for the `jest` devDependency in `app/package.json`; `node_modules/` is gitignored).
- Everything above is for running bare-metal. See the Docker section below for the containerized dev/prod setup, which is driven from the repo root, not `app/`.
- Root-level `Makefile` wraps the Docker commands: `make dev`, `make prod`, `make test` (runs both suites inside the `dev` image), `make build`, `make down`, `make clean`, `make help`. `help` is the first target in the file, so it's also the default `make` target with no args.

## Architecture

Everything server-side lives in the single file `app/app.py` — there's no blueprint/package split. It has two responsibilities:

1. **Page render** (`GET /`): reads the last 10 rows from the `messages` table and renders `templates/index.html`. `messages` appears to be a legacy/demo feature — nothing in the frontend writes to it.
2. **Track rating API** (`GET/POST /api/ratings`): lets a listener thumbs-up/down the currently playing track.

Rating design points that aren't obvious from a quick skim:
- Track identity is derived, not stored as a foreign key: `make_track_id(artist, title)` lowercases and joins `artist::title` into a string that's used directly as the `ratings.track_id` column. There's no separate `tracks` table.
- Listener identity is a random UUID (`rc_client_id`) set as a 2-year cookie on first visit, not an account system. It's set by whichever route responds first (`with_client_cookie` only sets it if absent).
- A `(track_id, client_id)` UNIQUE constraint plus `INSERT ... ON CONFLICT DO UPDATE` means one listener can only ever hold one vote per track — flipping up→down updates the existing row rather than adding a second one.
- `app.py` supports two DB backends from one code path: SQLite (default) or PostgreSQL if `DATABASE_URL` is set. `_PGConnection` wraps a psycopg2 connection to expose sqlite3.Connection's interface (`.execute()` returns a cursor, `?` placeholders — translated to `%s` internally via `sql.replace("?", "%s")`), so `get_rating_counts`/`get_user_rating`/the route bodies are written once and never branch on backend. `init_db()` *does* branch — Postgres needs `SERIAL PRIMARY KEY` instead of `INTEGER PRIMARY KEY AUTOINCREMENT` — and the Postgres import (`import psycopg2`) is lazy, done only inside the `USE_POSTGRES` branches, so `app/requirements.txt`/`requirements-dev.txt` (and therefore bare-metal/`dev`) never need psycopg2 installed at all.

**Frontend is entirely static JS/CSS, no build step.** `templates/index.html` + `static/player.js` + `static/rating.js` + `static/style.css` are served as-is by Flask/Jinja (`index.html` loads `rating.js` before `player.js`). `rating.js` holds the rating feature's pure decision logic (no DOM/fetch); `player.js` does everything else, including all DOM wiring and `fetch` calls — see the Testing section below for why that split exists. Key things `player.js` does that live outside this codebase's control:
- Streams live audio via `hls.js` (CDN-loaded) from a CloudFront HLS URL hardcoded at the top of `player.js` (same URL as `stream_URL.txt` at the repo root — keep them in sync if the stream endpoint ever changes).
- Polls a separate CloudFront JSON endpoint (`metadatav2.json`) every 15s for now-playing/recently-played info and a `cover.jpg` for album art. These are external services this app doesn't own; ratings are only fetched/submitted against the local `/api/ratings` API using the artist/title from that polled metadata.
- Rating UI state (up/down counts, which button is "pressed") is re-fetched from `/api/ratings` every time the polled track changes, not pushed from the server.

`RadioCalico_Style_Guide.txt` and the `RadioCalico*.png` / `RadioCalicoStyle.zip` files at the repo root are brand/design references for the frontend, not code.

## Testing

- Backend (`app/tests/`): pytest against `app.py` directly. `app/tests/conftest.py` sets `DB_PATH` to a tmp file *before* `app.py` is ever imported — `init_db()` runs at module import time, so importing without this first would create/touch the real `data/radiocalico.db`. The `client` fixture then points `DB_PATH` at a fresh per-test tmp file and re-runs `init_db()`, giving each test an isolated SQLite file. `test_ratings_logic.py` covers `make_track_id`/`get_rating_counts`/`get_user_rating` against an in-memory DB; `test_app_routes.py` covers the `/api/ratings` routes end-to-end via Flask's test client.
- Frontend (`app/tests/js/`): the rating feature's pure decision logic (query-string building, the "should this vote submit" guard, deriving button/count UI state from `{up, down, user_rating}`, track-change detection, quality/album label formatting) was pulled out of the `player.js` IIFE into `app/static/rating.js`, a small UMD module (`module.exports` in Node, `window.RatingLogic` in the browser). `player.js` still owns all DOM wiring and `fetch` calls and consumes `RatingLogic` as a global — `templates/index.html` loads `rating.js` before `player.js`. Jest tests `rating.js` directly via `require`; `player.js` itself stays untested since it's just DOM/fetch orchestration around the extracted logic.
- Both suites also run unchanged inside the Docker `dev` image (`docker compose run --rm dev python -m pytest` / `... npx jest`) — see Docker below.

## Docker

Root-level `Dockerfile` is a single multi-stage build: a shared `base` stage (installs `app/requirements.txt`, copies all of `app/` to `/app`, and defines a `HEALTHCHECK` against `/healthz` that every downstream Python stage inherits), then three independent downstream stages:

- **`dev`**: adds `nodejs`/`npm` via apt and runs `npm ci` + installs `app/requirements-dev.txt`, so both test suites can run inside the container. `CMD` is `python app.py` (the Flask debug/reload server, `debug=True`). Intended to be paired with a bind mount of `./app` over `/app` for live reload. Uses SQLite — no `DATABASE_URL` is set for this service.
- **`nginx`**: `FROM nginx:1.27-alpine`, unrelated to `base` (no Python in it at all) — just copies `nginx/default.conf` over the stock config. Pure reverse proxy: every request is `proxy_pass`'d to `http://prod:5000` (the compose service name), nothing is served from this container's own filesystem. Placed *before* `prod` in the Dockerfile specifically so `prod` stays the last stage — that's what a plain `docker build .` with no `--target` produces.
- **`prod`** (last stage = the implicit default target): installs `app/requirements-prod.txt` (`gunicorn` + `psycopg2-binary`, not just `gunicorn` — prod talks to Postgres). `CMD` is `gunicorn --preload --bind 0.0.0.0:5000 --workers 2 app:app`. Two things worth knowing:
  - gunicorn imports `app:app` directly, so `app.py`'s `if __name__ == "__main__"` block (and its `debug=True`) never executes in prod.
  - `--preload` is load-bearing, not an optimization: without it, each of the 2 workers imports `app.py` independently *after* forking, so both run module-level `init_db()` concurrently — against Postgres this races creating the same `SERIAL` sequence and crashes with `psycopg2.errors.UniqueViolation` on first boot. `--preload` runs `init_db()` once in the master before forking, so this can't happen. (SQLite's `dev` target doesn't hit this because nothing else contends for that file at that instant, but if `dev` ever grows multiple workers, the same fix would apply.)

`docker-compose.yml` at the repo root wires these into two independent stacks:

- **`dev`** (unchanged from before Postgres/nginx were added): bind-mounts `./app` for live reload, a named volume `app_node_modules:/app/node_modules` layered on top of that bind mount (otherwise the bind mount would shadow the `node_modules` installed at image-build time with the host's `app/node_modules`, or nothing on a fresh clone), and `./data:/data` + `DB_PATH=/data/radiocalico.db` — the *same* file as bare-metal's `data/radiocalico.db`, so switching between Docker-dev and bare-metal-dev shares data. Published on host port 5000.
- **Production is three services**, not one:
  - `postgres` (`postgres:16-alpine`): credentials are the `POSTGRES_USER`/`POSTGRES_PASSWORD`/`POSTGRES_DB` env vars in the compose file (all `radiocalico`/`radiocalico`/`radiocalico` — change before any real deployment). Data lives in a **named volume** `pg_data` (not a bind mount, unlike SQLite's `./data`) — Postgres's own data directory has permission/ownership expectations that don't play well with bind-mounting across host/container boundaries, so a Docker-managed volume is the right call here even though `dev` uses a bind mount for its DB file. Has a `pg_isready` `healthcheck`.
  - `prod`: `depends_on: postgres: condition: service_healthy`, and sets `DATABASE_URL=postgresql://radiocalico:radiocalico@postgres:5432/radiocalico` (the `postgres` host in that URL is the compose service name, resolved via Docker's internal DNS). No longer mounts `./data` or sets `DB_PATH` — those are dev-only now. No longer publishes a host port either.
  - `nginx`: `depends_on: prod: condition: service_healthy`, publishes host port **8000** (this is the one port-8000 change from before — it used to be `prod`'s own published port; now `prod` publishes nothing and `nginx` owns 8000, so the external contract "prod is on :8000" is preserved even though the internal plumbing changed).
  - Because of this `depends_on` chain, **`docker compose up nginx` brings up the entire production stack** (postgres → prod → nginx, in order, each gated on the previous one's healthcheck) — there's no separate "start everything" command needed.
- `.dockerignore` excludes `app/.venv`, `app/node_modules`, `app/.pytest_cache`, `app/coverage`, `__pycache__`, `data/*.db`, `.git`, and the repo-root `RadioCalico*` brand assets — none of those are needed inside the image (the frontend's own logo lives at `app/static/radiocalico-logo.png`, which *is* included). It does not exclude `nginx/` — that's needed by the `nginx` build stage.
