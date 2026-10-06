# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Running the app

- Backend: Python + Flask. Database: SQLite (plain file at `data/radiocalico.db`).
- `package.json` lives in `app/`, not the repo root — always `cd app` first, or `npm start` fails with `ENOENT ... package.json`.
- `npm start` (from `app/`) runs `.venv/bin/python app.py` — this is the standard entry point even though the backend is Flask, not Node.
- If `app/.venv` doesn't exist yet, create it and install deps from `app/requirements.txt` (just `flask`) before `npm start` will work.
- The dev server listens on `0.0.0.0:5000` with `debug=True` (set in `app.py`'s `__main__` block).
- `DB_PATH` env var overrides the SQLite file location; otherwise it resolves to `<repo>/data/radiocalico.db` relative to `app.py`, and `init_db()` creates the file/tables automatically on import (runs at module load, not just under `__main__`).
- No test suite exists in this repo.

## Architecture

Everything server-side lives in the single file `app/app.py` — there's no blueprint/package split. It has two responsibilities:

1. **Page render** (`GET /`): reads the last 10 rows from the `messages` table and renders `templates/index.html`. `messages` appears to be a legacy/demo feature — nothing in the frontend writes to it.
2. **Track rating API** (`GET/POST /api/ratings`): lets a listener thumbs-up/down the currently playing track.

Rating design points that aren't obvious from a quick skim:
- Track identity is derived, not stored as a foreign key: `make_track_id(artist, title)` lowercases and joins `artist::title` into a string that's used directly as the `ratings.track_id` column. There's no separate `tracks` table.
- Listener identity is a random UUID (`rc_client_id`) set as a 2-year cookie on first visit, not an account system. It's set by whichever route responds first (`with_client_cookie` only sets it if absent).
- A `(track_id, client_id)` UNIQUE constraint plus `INSERT ... ON CONFLICT DO UPDATE` means one listener can only ever hold one vote per track — flipping up→down updates the existing row rather than adding a second one.

**Frontend is entirely static JS/CSS, no build step.** `templates/index.html` + `static/player.js` + `static/style.css` are served as-is by Flask/Jinja. Key things `player.js` does that live outside this codebase's control:
- Streams live audio via `hls.js` (CDN-loaded) from a CloudFront HLS URL hardcoded at the top of `player.js` (same URL as `stream_URL.txt` at the repo root — keep them in sync if the stream endpoint ever changes).
- Polls a separate CloudFront JSON endpoint (`metadatav2.json`) every 15s for now-playing/recently-played info and a `cover.jpg` for album art. These are external services this app doesn't own; ratings are only fetched/submitted against the local `/api/ratings` API using the artist/title from that polled metadata.
- Rating UI state (up/down counts, which button is "pressed") is re-fetched from `/api/ratings` every time the polled track changes, not pushed from the server.

`RadioCalico_Style_Guide.txt` and the `RadioCalico*.png` / `RadioCalicoStyle.zip` files at the repo root are brand/design references for the frontend, not code.
