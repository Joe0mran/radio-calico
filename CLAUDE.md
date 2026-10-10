# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Running the app

- Backend: Python + Flask. Database: SQLite (plain file at `data/radiocalico.db`).
- `package.json` lives in `app/`, not the repo root — always `cd app` first, or `npm start` fails with `ENOENT ... package.json`.
- `npm start` (from `app/`) runs `.venv/bin/python app.py` — this is the standard entry point even though the backend is Flask, not Node.
- If `app/.venv` doesn't exist yet, create it and install deps from `app/requirements.txt` (just `flask`) before `npm start` will work.
- The dev server listens on `0.0.0.0:5000` with `debug=True` (set in `app.py`'s `__main__` block).
- `DB_PATH` env var overrides the SQLite file location; otherwise it resolves to `<repo>/data/radiocalico.db` relative to `app.py`, and `init_db()` creates the file/tables automatically on import (runs at module load, not just under `__main__`).
- Backend tests: `cd app && .venv/bin/python -m pytest` (needs `pytest` from `app/requirements-dev.txt`, installed separately from the runtime `requirements.txt`).
- Frontend tests: `cd app && npx jest` (needs `npm install` for the `jest` devDependency in `app/package.json`; `node_modules/` is gitignored).
- Everything above is for running bare-metal. See the Docker section below for the containerized dev/prod setup, which is driven from the repo root, not `app/`.

## Architecture

Everything server-side lives in the single file `app/app.py` — there's no blueprint/package split. It has two responsibilities:

1. **Page render** (`GET /`): reads the last 10 rows from the `messages` table and renders `templates/index.html`. `messages` appears to be a legacy/demo feature — nothing in the frontend writes to it.
2. **Track rating API** (`GET/POST /api/ratings`): lets a listener thumbs-up/down the currently playing track.

Rating design points that aren't obvious from a quick skim:
- Track identity is derived, not stored as a foreign key: `make_track_id(artist, title)` lowercases and joins `artist::title` into a string that's used directly as the `ratings.track_id` column. There's no separate `tracks` table.
- Listener identity is a random UUID (`rc_client_id`) set as a 2-year cookie on first visit, not an account system. It's set by whichever route responds first (`with_client_cookie` only sets it if absent).
- A `(track_id, client_id)` UNIQUE constraint plus `INSERT ... ON CONFLICT DO UPDATE` means one listener can only ever hold one vote per track — flipping up→down updates the existing row rather than adding a second one.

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

Root-level `Dockerfile` is a single multi-stage build: a shared `base` stage (installs `app/requirements.txt`, copies all of `app/` to `/app`), then two independent downstream stages:

- **`dev`**: adds `nodejs`/`npm` via apt and runs `npm ci` + installs `app/requirements-dev.txt`, so both test suites can run inside the container. `CMD` is `python app.py` (the Flask debug/reload server, `debug=True`). Intended to be paired with a bind mount of `./app` over `/app` for live reload.
- **`prod`** (the last stage, so it's what a plain `docker build .` with no `--target` produces): only adds `gunicorn`. `CMD` is `gunicorn --bind 0.0.0.0:5000 --workers 2 app:app` — gunicorn imports `app:app` directly, so `app.py`'s `if __name__ == "__main__"` block (and its `debug=True`) never executes in prod.

`docker-compose.yml` at the repo root defines both as services (`dev`, `prod`), built from this one Dockerfile via `target:`. Non-obvious points:
- Both mount `./data:/data` and set `DB_PATH=/data/radiocalico.db`. This isn't arbitrary: `app.py`'s default `DB_PATH` resolution is `<dirname of app.py>/../data/radiocalico.db`, and since `WORKDIR /app` in the image, that's already `/data/radiocalico.db` — the compose env var just makes it explicit. The `dev` service's bind-mounted `./data` is the *same* file as the repo's bare-metal `data/radiocalico.db`, so dev-in-Docker and dev-on-bare-metal share data if you switch between them.
- `dev` additionally mounts a **named volume** `app_node_modules` at `/app/node_modules`, layered on top of the `./app:/app` bind mount. Without it, the bind mount would shadow the `node_modules` installed during the image build with the host's `app/node_modules` (or nothing, on a fresh clone) every time the container starts.
- `dev` publishes container port 5000 to host port 5000; `prod` publishes it to host port **8000** (not 5000) specifically so both services can run at once without a port clash.
- `.dockerignore` excludes `app/.venv`, `app/node_modules`, `app/.pytest_cache`, `__pycache__`, `data/*.db`, `.git`, and the repo-root `RadioCalico*` brand assets — none of those are needed inside the image (the frontend's own logo lives at `app/static/radiocalico-logo.png`, which *is* included).
