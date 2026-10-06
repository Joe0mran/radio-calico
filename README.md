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

No test suite exists yet.

## How it works

- `GET /` renders the player page (`templates/index.html`).
- `GET /api/ratings?artist=...&title=...` returns the up/down vote counts
  and the current listener's own vote for a track.
- `POST /api/ratings` submits a vote (`{"artist", "title", "rating": "up"|"down"}`).
  A listener is identified by a random UUID stored in a 2-year `rc_client_id`
  cookie, not an account system, and can hold at most one vote per track —
  flipping up/down updates the existing vote rather than adding a new one.
- `GET /healthz` is a liveness check.

Track identity is derived rather than stored as a foreign key: artist and
title are lowercased and joined (`artist::title`) into the `ratings.track_id`
column, so there's no separate `tracks` table.

The frontend (`static/player.js`) streams live audio from a CloudFront HLS
URL (see `stream_URL.txt`) and polls a separate CloudFront JSON endpoint
every 15 seconds for now-playing info and cover art. Those are external
services this app doesn't own — only ratings are served locally, keyed off
the artist/title from that polled metadata.

## Project layout

```
app/
  app.py              # entire backend: page render + ratings API
  requirements.txt
  package.json        # npm wrapper around the Flask entry point
  static/
    player.js          # HLS playback, metadata polling, rating UI
    style.css
  templates/
    index.html
data/
  radiocalico.db      # created on first run
stream_URL.txt        # HLS stream URL (keep in sync with player.js)
RadioCalico_Style_Guide.txt  # brand/design reference
```

## Design assets

`RadioCalico_Style_Guide.txt` and the `RadioCalico*.png` / `RadioCalicoStyle.zip`
files at the repo root are brand/design references, not code.
