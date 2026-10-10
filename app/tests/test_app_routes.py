import app as app_module


def test_get_ratings_requires_title(client):
    response = client.get("/api/ratings?artist=Daft+Punk")
    assert response.status_code == 400
    assert response.get_json() == {"error": "title is required"}


def test_get_ratings_defaults_to_zero_for_an_unrated_track(client):
    response = client.get("/api/ratings?artist=Daft+Punk&title=One+More+Time")
    assert response.status_code == 200
    assert response.get_json() == {"up": 0, "down": 0, "user_rating": None}


def test_get_ratings_sets_the_client_cookie_on_first_visit(client):
    response = client.get("/api/ratings?title=One+More+Time")
    assert app_module.CLIENT_COOKIE in response.headers.get("Set-Cookie", "")


def test_post_rating_requires_title_and_a_valid_rating_value(client):
    missing_title = client.post("/api/ratings", json={"artist": "Daft Punk", "rating": "up"})
    assert missing_title.status_code == 400

    bad_rating = client.post(
        "/api/ratings", json={"artist": "Daft Punk", "title": "One More Time", "rating": "sideways"}
    )
    assert bad_rating.status_code == 400


def test_post_rating_then_get_reflects_the_vote(client):
    post_response = client.post(
        "/api/ratings", json={"artist": "Daft Punk", "title": "One More Time", "rating": "up"}
    )
    assert post_response.status_code == 200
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
