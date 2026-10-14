import os

import pytest

import app as app_module

# Run via `make test-postgres`, which brings up a throwaway Postgres
# service and sets this. Bare `pytest` (no DATABASE_URL) skips this whole
# file instead of failing -- and importantly, psycopg2 is only imported
# inside the fixture below, never at module level, so collecting this file
# doesn't require psycopg2 to be installed when the suite is skipped.
TEST_DATABASE_URL = os.environ.get("DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="needs a real Postgres: run via `make test-postgres`, which sets DATABASE_URL",
)


@pytest.fixture
def client(monkeypatch):
    import psycopg2

    monkeypatch.setattr(app_module, "DATABASE_URL", TEST_DATABASE_URL)
    monkeypatch.setattr(app_module, "USE_POSTGRES", True)
    app_module.init_db()

    conn = psycopg2.connect(TEST_DATABASE_URL)
    conn.autocommit = True
    conn.cursor().execute("TRUNCATE ratings, messages RESTART IDENTITY")
    conn.close()

    app_module.app.testing = True
    with app_module.app.test_client() as test_client:
        yield test_client


def test_init_db_is_idempotent_against_an_already_initialized_schema(client):
    # The fixture already ran init_db() once; every prod container restart
    # does the same against an existing database, so this must not raise.
    app_module.init_db()


def test_get_ratings_defaults_to_zero_for_an_unrated_track(client):
    response = client.get("/api/ratings?artist=Daft+Punk&title=One+More+Time")
    assert response.status_code == 200
    assert response.get_json() == {"up": 0, "down": 0, "user_rating": None}


def test_post_rating_then_get_reflects_the_vote(client):
    post_response = client.post(
        "/api/ratings", json={"artist": "Daft Punk", "title": "One More Time", "rating": "up"}
    )
    assert post_response.get_json() == {"user_rating": "up", "up": 1, "down": 0}

    get_response = client.get("/api/ratings?artist=Daft+Punk&title=One+More+Time")
    assert get_response.get_json() == {"up": 1, "down": 0, "user_rating": "up"}


def test_flipping_a_vote_moves_it_instead_of_adding_a_second_vote(client):
    client.post("/api/ratings", json={"artist": "Daft Punk", "title": "One More Time", "rating": "up"})
    flip_response = client.post(
        "/api/ratings", json={"artist": "Daft Punk", "title": "One More Time", "rating": "down"}
    )

    assert flip_response.get_json() == {"user_rating": "down", "up": 0, "down": 1}


def test_different_clients_vote_independently_on_the_same_track(client):
    first_vote = client.post(
        "/api/ratings", json={"artist": "Daft Punk", "title": "One More Time", "rating": "up"}
    )
    client.delete_cookie(app_module.CLIENT_COOKIE)
    second_vote = client.post(
        "/api/ratings", json={"artist": "Daft Punk", "title": "One More Time", "rating": "down"}
    )

    assert first_vote.get_json()["up"] == 1
    assert second_vote.get_json() == {"user_rating": "down", "up": 1, "down": 1}


def test_artist_and_title_are_case_insensitive_for_rating_identity(client):
    client.post("/api/ratings", json={"artist": "Daft Punk", "title": "One More Time", "rating": "up"})
    response = client.get("/api/ratings?artist=DAFT+PUNK&title=one+more+time")

    assert response.get_json() == {"up": 1, "down": 0, "user_rating": "up"}
