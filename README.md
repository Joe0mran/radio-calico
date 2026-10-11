# RadioCalico

RadioCalico is a live internet radio player with a listener rating feature.
It streams audio via HLS, shows now-playing metadata and album art, and lets
listeners thumbs-up/down the current track.

## Stack

- **Backend:** Python + Flask
- **Database:** SQLite (plain file at `data/radiocalico.db`)
- **Frontend:** static JS/CSS, no build step (`hls.js` loaded from a CDN for HLS playback)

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

The `Dockerfile` at the repo root is a multi-stage build with a `dev` and a
`prod` target, orchestrated by `docker-compose.yml`. Run everything from the
repo root (not `app/`) and `data/` persists across restarts via a bind mount.

```bash
docker compose up dev    # http://localhost:5000, Flask debug/reload server
```

```bash
docker compose up --build prod   # http://localhost:8000, served by Gunicorn
```

- **dev**: bind-mounts `./app` into the container for live reload, and bakes
  in Node/npm so both test suites can run inside it without installing
  anything locally:
  ```bash
  docker compose run --rm dev python -m pytest
  docker compose run --rm dev npx jest
  ```
- **prod**: an immutable image — no Node, no debug mode, no bind-mounted
  source — running `gunicorn app:app`.

Without compose, the equivalent plain Docker commands are:

```bash
docker build --target prod -t radiocalico:prod .
docker run -p 8000:5000 -v "$(pwd)/data:/data" radiocalico:prod
```

Other useful Docker commands:

```bash
docker compose ps              # container status, including the HEALTHCHECK state ("healthy")
docker compose logs -f dev     # tail a running service's logs
docker compose down            # stop and remove containers + network (data/ is untouched)
docker build --no-cache --target prod -t radiocalico:prod .   # rebuild from scratch, skipping layer cache
```

## Testing

The commands below also work unchanged inside the `dev` Docker image (see
Docker section above) if you'd rather not install Python/Node locally —
just run them as `docker compose run --rm dev <command>` instead of `cd app && <command>`.

### Backend (pytest)

```bash
cd app
.venv/bin/pip install -r requirements-dev.txt        # one-time setup
.venv/bin/python -m pytest                            # run everything (19 tests)
.venv/bin/python -m pytest -v                         # verbose, one line per test
.venv/bin/python -m pytest tests/test_app_routes.py   # just one file
.venv/bin/python -m pytest -k flip                    # only tests whose name matches
```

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
Dockerfile              # multi-stage build: base -> dev, base -> prod
docker-compose.yml       # dev (bind-mount + Node/Jest) and prod (Gunicorn) services
.dockerignore
app/
  app.py              # entire backend: page render + ratings API
  requirements.txt
  requirements-dev.txt # adds pytest
  package.json        # npm wrapper around the Flask entry point; jest devDependency
  jest.config.js
  static/
    player.js          # HLS playback, metadata polling, rating UI (DOM/fetch wiring only)
    rating.js          # pure rating-decision logic, shared with player.js and Jest
    style.css
  templates/
    index.html
  tests/
    conftest.py          # pytest fixtures (isolated tmp SQLite per test)
    test_ratings_logic.py
    test_app_routes.py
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
