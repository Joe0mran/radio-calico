import os
import sqlite3
import uuid

from flask import Flask, g, jsonify, make_response, render_template, request

DB_PATH = os.environ.get(
    "DB_PATH", os.path.join(os.path.dirname(__file__), "..", "data", "radiocalico.db")
)

# Dev/tests always use SQLite. Prod sets DATABASE_URL (see docker-compose.yml)
# to switch to Postgres instead — nothing else in this module needs to care
# which one is active, see _PGConnection below.
DATABASE_URL = os.environ.get("DATABASE_URL")
USE_POSTGRES = bool(DATABASE_URL)

CLIENT_COOKIE = "rc_client_id"
CLIENT_COOKIE_MAX_AGE = 60 * 60 * 24 * 365 * 2  # 2 years

app = Flask(__name__)


class _PGConnection:
    """Adapts a psycopg2 connection to sqlite3.Connection's surface
    (.execute() returning a cursor, "?" placeholders) so every query below
    is written once and runs unchanged against either backend.

    psycopg2 uses pyformat ("%s") parameter markers, so a literal "%" in
    SQL (e.g. a LIKE pattern) would otherwise be misread as the start of a
    marker -- escaped to "%%" first. A literal "?" in SQL text is still
    not supported, since it would be indistinguishable from a placeholder.
    """

    def __init__(self, conn):
        self._conn = conn

    def execute(self, sql, params=()):
        cur = self._conn.cursor()
        cur.execute(sql.replace("%", "%%").replace("?", "%s"), params)
        return cur

    def commit(self):
        self._conn.commit()

    def close(self):
        self._conn.close()


def get_db():
    if "db" not in g:
        if USE_POSTGRES:
            import psycopg2
            import psycopg2.extras

            raw_conn = psycopg2.connect(DATABASE_URL, cursor_factory=psycopg2.extras.RealDictCursor)
            g.db = _PGConnection(raw_conn)
        else:
            g.db = sqlite3.connect(DB_PATH)
            g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    if USE_POSTGRES:
        import psycopg2

        conn = psycopg2.connect(DATABASE_URL)
        conn.autocommit = True
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id SERIAL PRIMARY KEY,
                body TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS ratings (
                id SERIAL PRIMARY KEY,
                track_id TEXT NOT NULL,
                artist TEXT,
                title TEXT,
                client_id TEXT NOT NULL,
                rating TEXT NOT NULL CHECK (rating IN ('up', 'down')),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (track_id, client_id)
            )
            """
        )
        conn.close()
        return

    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            body TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS ratings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            track_id TEXT NOT NULL,
            artist TEXT,
            title TEXT,
            client_id TEXT NOT NULL,
            rating TEXT NOT NULL CHECK (rating IN ('up', 'down')),
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (track_id, client_id)
        )
        """
    )
    db.commit()
    db.close()


def make_track_id(artist, title):
    return "{}::{}".format((artist or "").strip().lower(), (title or "").strip().lower())


def get_rating_counts(db, track_id):
    rows = db.execute(
        "SELECT rating, COUNT(*) AS n FROM ratings WHERE track_id = ? GROUP BY rating",
        (track_id,),
    ).fetchall()
    counts = {"up": 0, "down": 0}
    for row in rows:
        counts[row["rating"]] = row["n"]
    return counts


def get_user_rating(db, track_id, client_id):
    if not client_id:
        return None
    row = db.execute(
        "SELECT rating FROM ratings WHERE track_id = ? AND client_id = ?",
        (track_id, client_id),
    ).fetchone()
    return row["rating"] if row else None


def with_client_cookie(resp, client_id):
    if not request.cookies.get(CLIENT_COOKIE):
        resp.set_cookie(
            CLIENT_COOKIE,
            client_id,
            max_age=CLIENT_COOKIE_MAX_AGE,
            samesite="Lax",
        )
    return resp


@app.route("/")
def index():
    db = get_db()
    messages = db.execute(
        "SELECT body, created_at FROM messages ORDER BY id DESC LIMIT 10"
    ).fetchall()
    resp = make_response(render_template("index.html", messages=messages))
    client_id = request.cookies.get(CLIENT_COOKIE) or str(uuid.uuid4())
    return with_client_cookie(resp, client_id)


@app.route("/api/ratings")
def get_ratings():
    artist = request.args.get("artist", "")
    title = request.args.get("title", "")
    if not title:
        return jsonify({"error": "title is required"}), 400

    track_id = make_track_id(artist, title)
    client_id = request.cookies.get(CLIENT_COOKIE) or str(uuid.uuid4())
    db = get_db()
    counts = get_rating_counts(db, track_id)
    user_rating = get_user_rating(db, track_id, client_id)

    resp = jsonify({"up": counts["up"], "down": counts["down"], "user_rating": user_rating})
    return with_client_cookie(resp, client_id)


@app.route("/api/ratings", methods=["POST"])
def post_rating():
    data = request.get_json(silent=True) or {}
    artist = (data.get("artist") or "").strip()
    title = (data.get("title") or "").strip()
    rating = data.get("rating")

    if not title or rating not in ("up", "down"):
        return jsonify({"error": "artist, title and a rating of 'up' or 'down' are required"}), 400

    track_id = make_track_id(artist, title)
    client_id = request.cookies.get(CLIENT_COOKIE) or str(uuid.uuid4())
    db = get_db()

    # One row per (track_id, client_id): a repeat vote updates that row in
    # place, so a listener can flip between up/down but never holds both,
    # and never counts more than once toward either total.
    db.execute(
        """
        INSERT INTO ratings (track_id, artist, title, client_id, rating)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT (track_id, client_id)
        DO UPDATE SET rating = excluded.rating, created_at = CURRENT_TIMESTAMP
        """,
        (track_id, artist, title, client_id, rating),
    )
    db.commit()

    counts = get_rating_counts(db, track_id)
    resp = jsonify({"user_rating": rating, "up": counts["up"], "down": counts["down"]})
    return with_client_cookie(resp, client_id)


@app.route("/healthz")
def healthz():
    return {"status": "ok"}


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
