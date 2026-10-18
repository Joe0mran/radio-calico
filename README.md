# RadioCalico

RadioCalico is a live internet radio player with a listener rating feature.
It streams audio via HLS, shows now-playing metadata and album art, and lets
listeners thumbs-up/down the current track.

## Stack

- **Backend:** Python + Flask
- **Database:** SQLite (plain file at `data/radiocalico.db`) for bare-metal/dev; **PostgreSQL** in the Docker production stack (see Docker section)
- **Frontend:** static JS/CSS, no build step (`hls.js` loaded from a CDN for HLS playback); served by **nginx** as a reverse proxy in the Docker production stack

## Getting started

```bash
cd app
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
npm start
```

`npm start` runs `.venv/bin/python app.py` under the hood — Flask is the
server, `npm` is just the launcher. The dev server listens on
`0.0.0.0:5000` with debug mode enabled.

The SQLite database is created automatically on first run at
`data/radiocalico.db` (relative to the repo root). Override the location
with the `DB_PATH` environment variable.

## Docker

The `Dockerfile` at the repo root is a multi-stage build with `dev`, `prod`,
and `nginx` targets, orchestrated by `docker-compose.yml`. Run everything
from the repo root (not `app/`).

A `Makefile` wraps the common commands below — `make help` lists them:

```bash
make dev            # same as `docker compose up --build dev`
make prod           # same as `docker compose up -d --build nginx`
make test            # same as the two `docker compose run --rm dev ...` test commands below
make test-postgres   # run the Postgres-backed test suite against a throwaway Postgres (see Testing)
make security        # run `npm audit` against the frontend's npm dependencies (see Testing)
make build          # build dev, prod, and nginx without starting anything
make down           # docker compose down
make clean          # docker compose down -v (also wipes Postgres data + dev's node_modules volume)
```

Every target above needs `POSTGRES_PASSWORD` (`docker-compose.yml` interpolates
the whole file for any compose command, not just the services that use
Postgres) — so every Makefile target depends on a local `.env` file and
**generates one with a random password automatically if it doesn't exist**.
You don't need to do anything for this to work; see "Credentials" below if
you want to set your own instead.

The rest of this section is the plain `docker compose`/`docker build`
equivalents, for when you want more control than the Makefile gives you.

```bash
docker compose up dev    # http://localhost:5000, Flask debug/reload server, SQLite
```

- **dev**: bind-mounts `./app` into the container for live reload, bakes in
  Node/npm so both test suites can run inside it, and uses SQLite via a
  bind-mounted `./data` — same database file as bare-metal dev.
  ```bash
  docker compose run --rm dev python -m pytest
  docker compose run --rm dev npx jest
  ```

Production is three services instead of one: `postgres` (the database),
`prod` (the Flask app under Gunicorn, talking to Postgres), and `nginx` (a
reverse proxy in front of `prod`, the only one with a published port).
`nginx` depends on `prod`, which depends on `postgres`, so starting `nginx`
brings up the whole stack:

```bash
docker compose up -d --build nginx   # http://localhost:8000, the full prod stack
```

```bash
docker compose ps     # all three should show "healthy" once ready
```

Postgres data persists in a named volume (`pg_data`) across restarts;
`docker compose down` leaves it alone, `docker compose down -v` deletes it.

**Credentials:** `docker-compose.yml` requires `POSTGRES_PASSWORD` (no
insecure default is committed) and reads it from a `.env` file at the repo
root, which **every Makefile target generates automatically with a random
password if it doesn't already exist** — there's nothing to set up by
default. To use your own instead, `cp .env.example .env` and edit it before
running `make prod`; `.env` is gitignored, so real credentials are never
committed. Postgres only reads `POSTGRES_PASSWORD` the *first* time its data
directory is initialized — if you change the password in `.env` after
`pg_data` already exists, Postgres will keep using the old one and `prod`
will fail to authenticate. Run `make clean` (wipes `pg_data`) or revert to
the old password to fix that.

**This "prod" stack is a reference production *topology* for this
exercise** (nginx → gunicorn → Postgres, each with a healthcheck), not a
hardened deployment. There's no TLS, no secrets manager, no backup strategy
for `pg_data`, and no migration tool (schema changes are a hand-written
`CREATE TABLE IF NOT EXISTS`, see `init_db()` in `app.py`). Treat `make
prod` as "a realistic local/staging stack to develop and test against,"
not as something to point real users at without further hardening.

Without compose, the equivalent plain Docker commands for the app image are:

```bash
docker build --target prod -t radiocalico:prod .
docker run -p 8000:5000 -e DATABASE_URL=postgresql://... radiocalico:prod
```

Other useful Docker commands:

```bash
docker compose ps                 # container status, including the HEALTHCHECK state ("healthy")
docker compose logs -f prod       # tail a running service's logs (or nginx / postgres / dev)
docker compose down               # stop and remove containers + network (named volumes untouched)
docker compose down -v            # also remove volumes (wipes Postgres data and dev's node_modules volume)
docker compose exec postgres psql -U "$(grep ^POSTGRES_USER .env | cut -d= -f2)" -d "$(grep ^POSTGRES_DB .env | cut -d= -f2)"   # inspect the prod database directly
docker build --no-cache --target prod -t radiocalico:prod .       # rebuild from scratch, skipping layer cache
```

## Testing

The commands below also work unchanged inside the `dev` Docker image (see
Docker section above) if you'd rather not install Python/Node locally —
just run them as `docker compose run --rm dev <command>` instead of `cd app && <command>`.

### Backend (pytest)

```bash
cd app
.venv/bin/pip install -r requirements-dev.txt        # one-time setup
.venv/bin/python -m pytest                            # run everything (25 tests, 6 skipped)
.venv/bin/python -m pytest -v                         # verbose, one line per test
.venv/bin/python -m pytest tests/test_app_routes.py   # just one file
.venv/bin/python -m pytest -k flip                    # only tests whose name matches
```

That run skips 6 tests in `tests/test_postgres_integration.py` — they need
a real Postgres (`DATABASE_URL` set) and don't run bare-metal. Run them via:

```bash
make test-postgres   # same as `docker compose --profile test run --rm test-postgres`
```

This brings up a throwaway, non-persistent Postgres (fixed test-only
credentials, `tmpfs` storage, no named volume — completely separate from
the real `postgres`/`pg_data` the prod stack uses), runs the Postgres
route tests against it, and tears the throwaway database back down,
preserving pytest's exit code. `tests/test_pg_adapter.py` additionally
unit-tests the `?`→`%s`/`%`-escaping logic in `_PGConnection` directly
against a fake connection — no database needed, so those always run as
part of the normal (SQLite) test suite above.

### Frontend (Jest)

```bash
cd app
npm install                        # one-time setup
npx jest                           # run everything (16 tests)
npx jest rating.test.js            # just one file
npx jest -t "formatQualityLabel"   # only tests whose name matches
npx jest --watch                   # re-run on file change
npx jest --coverage                # with a coverage summary
```

### Security scanning (npm audit)

```bash
cd app
npm install     # one-time setup
npm audit       # same as `npm run audit`
```

```bash
make security   # same as `docker compose run --rm dev npm audit`
```

This checks `app/package-lock.json`'s npm dependency tree against the npm
advisory database. It only covers the frontend's npm packages (currently
just `jest` and its transitive dependencies).

### Security scanning (Python and Docker, CI-only)

Two more scans run in `.github/workflows/ci.yml` on every push/PR — neither
has a Makefile target, since they don't need Docker:

```bash
cd app
pip install pip-audit
pip-audit -r requirements.txt -r requirements-prod.txt   # the deps that ship to prod
```

```bash
docker build --target prod -t radiocalico-prod:local .
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
  aquasec/trivy:latest image --severity HIGH,CRITICAL --ignore-unfixed radiocalico-prod:local
```

The Docker scan also builds and scans `nginx` the same way, but report-only
— `nginx:1.27-alpine`'s base OS currently carries vulnerabilities unrelated
to this repo's own code, and fixing those means deliberately bumping that
base image as its own change. `dev` isn't scanned; it's a developer-only
image that's never deployed.

## How it works

- `GET /` renders the player page (`templates/index.html`).
- `GET /api/ratings?artist=...&title=...` returns the up/down vote counts
  and the current listener's own vote for a track.
- `POST /api/ratings` submits a vote (`{"artist", "title", "rating": "up"|"down"}`).
  A listener is identified by a random UUID stored in a 2-year `rc_client_id`
  cookie, not an account system, and can hold at most one vote per track —
  flipping up/down updates the existing vote rather than adding a new one.
- `GET /healthz` is a liveness check. The Docker images run it as a `HEALTHCHECK`, so `docker compose ps` shows `healthy`.

Track identity is derived rather than stored as a foreign key: artist and
title are lowercased and joined (`artist::title`) into the `ratings.track_id`
column, so there's no separate `tracks` table.

The same `app.py` runs against either database: SQLite by default, or
PostgreSQL if a `DATABASE_URL` env var is set (only the Docker prod stack
sets it). A small adapter (`_PGConnection` in `app.py`) makes a psycopg2
connection look like a `sqlite3.Connection` — same `.execute()`/`.commit()`
calls, `?` placeholders translated to `%s` — so every query is written once.

The frontend (`static/player.js`) streams live audio from a CloudFront HLS
URL (see `stream_URL.txt`) and polls a separate CloudFront JSON endpoint
every 15 seconds for now-playing info and cover art. Those are external
services this app doesn't own — only ratings are served locally, keyed off
the artist/title from that polled metadata.

The rating feature's logic is split across two files: `static/rating.js`
holds pure decision logic (building the ratings query string, the
submit-vote guard, deriving button/count UI state, track-change detection,
quality/album label formatting) with no DOM or `fetch` calls, so it can be
unit tested directly; `static/player.js` owns all DOM wiring and `fetch`
calls and consumes `rating.js` as the `window.RatingLogic` global.
`templates/index.html` loads `rating.js` before `player.js`.

## Project layout

```
Dockerfile              # multi-stage build: base -> dev, base -> nginx, base -> prod
docker-compose.yml       # dev (SQLite); postgres + prod (Gunicorn) + nginx (prod stack);
                         # postgres-test + test-postgres (throwaway, "test" profile)
Makefile                # make dev / prod / test / test-postgres / security / build / down / clean
.env.example             # copy to .env for your own Postgres password (gitignored);
                         # the Makefile generates a random one automatically otherwise
.dockerignore
nginx/
  default.conf          # reverse proxy config: everything -> prod:5000
app/
  app.py              # entire backend: page render + ratings API (SQLite or Postgres)
  requirements.txt
  requirements-dev.txt  # adds pytest + psycopg2-binary (for test-postgres)
  requirements-prod.txt # adds gunicorn + psycopg2-binary
  package.json        # npm wrapper around the Flask entry point; jest devDependency
  jest.config.js
  static/
    player.js          # HLS playback, metadata polling, rating UI (DOM/fetch wiring only)
    rating.js          # pure rating-decision logic, shared with player.js and Jest
    style.css
  templates/
    index.html
  tests/
    conftest.py              # pytest fixtures (isolated tmp SQLite per test)
    test_ratings_logic.py
    test_app_routes.py
    test_pg_adapter.py        # _PGConnection unit tests, no database needed
    test_postgres_integration.py  # real-Postgres route tests, needs `make test-postgres`
    js/
      rating.test.js
data/
  radiocalico.db      # created on first run
stream_URL.txt        # HLS stream URL (keep in sync with player.js)
RadioCalico_Style_Guide.txt  # brand/design reference
```

## Design assets

`RadioCalico_Style_Guide.txt` and the `RadioCalico*.png` / `RadioCalicoStyle.zip`
files at the repo root are brand/design references, not code.
