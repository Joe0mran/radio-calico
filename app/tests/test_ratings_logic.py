import sqlite3

import pytest

from app import get_rating_counts, get_user_rating, make_track_id


@pytest.fixture
def db():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE ratings (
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
    yield conn
    conn.close()


def insert_rating(db, track_id, client_id, rating):
    db.execute(
        "INSERT INTO ratings (track_id, artist, title, client_id, rating) VALUES (?, '', '', ?, ?)",
        (track_id, client_id, rating),
    )
    db.commit()


class TestMakeTrackId:
    def test_lowercases_and_joins_artist_and_title(self):
        assert make_track_id("Daft Punk", "One More Time") == "daft punk::one more time"

    def test_strips_surrounding_whitespace(self):
        assert make_track_id("  Daft Punk  ", "  One More Time  ") == "daft punk::one more time"

    def test_tolerates_missing_artist(self):
        assert make_track_id(None, "One More Time") == "::one more time"

    def test_is_case_and_whitespace_insensitive_for_the_same_track(self):
        assert make_track_id("Daft Punk", "One More Time") == make_track_id(
            "  DAFT PUNK", "one more time  "
        )


class TestGetRatingCounts:
    def test_returns_zero_counts_for_an_unrated_track(self, db):
        assert get_rating_counts(db, "daft punk::one more time") == {"up": 0, "down": 0}

    def test_counts_up_and_down_votes_separately(self, db):
        track_id = "daft punk::one more time"
        insert_rating(db, track_id, "client-1", "up")
        insert_rating(db, track_id, "client-2", "up")
        insert_rating(db, track_id, "client-3", "down")

        assert get_rating_counts(db, track_id) == {"up": 2, "down": 1}

    def test_does_not_count_votes_for_other_tracks(self, db):
        insert_rating(db, "track-a", "client-1", "up")
        insert_rating(db, "track-b", "client-1", "down")

        assert get_rating_counts(db, "track-a") == {"up": 1, "down": 0}


class TestGetUserRating:
    def test_returns_none_when_client_id_is_falsy(self, db):
        assert get_user_rating(db, "track-a", "") is None
        assert get_user_rating(db, "track-a", None) is None

    def test_returns_none_when_client_has_not_voted(self, db):
        assert get_user_rating(db, "track-a", "client-1") is None

    def test_returns_the_client_vote_for_that_track(self, db):
        insert_rating(db, "track-a", "client-1", "down")
        assert get_user_rating(db, "track-a", "client-1") == "down"

    def test_does_not_leak_votes_from_other_clients(self, db):
        insert_rating(db, "track-a", "client-1", "up")
        assert get_user_rating(db, "track-a", "client-2") is None
