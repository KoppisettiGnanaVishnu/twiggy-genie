import pytest

import db
import seed


def error_code(response) -> str:
    return response.json()["error"]["code"]


def test_sign_up_log_in_and_read_profile(client, new_user):
    user = new_user(diet="Non-Veg", allergens=["Peanuts"], city="pune", default_budget=500)
    login = client.post(
        "/api/auth/login", json={"email": user["email"].upper(), "password": user["password"]}
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['token']}"}
    profile = client.get("/api/profile", headers=headers).json()
    assert profile["diet"] == "nonveg"
    assert profile["allergens"] == ["peanut"]
    assert profile["city"] == "Pune"
    assert profile["default_budget"] == 500


def test_wrong_password_and_unknown_email_look_the_same(client, new_user):
    user = new_user()
    wrong = client.post("/api/auth/login", json={"email": user["email"], "password": "nope-nope"})
    unknown = client.post(
        "/api/auth/login", json={"email": "nobody@example.com", "password": "nope-nope"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_password_guessing_is_blocked(client, new_user):
    user = new_user()
    for _ in range(10):
        client.post("/api/auth/login", json={"email": user["email"], "password": "guess-guess"})
    blocked = client.post(
        "/api/auth/login", json={"email": user["email"], "password": user["password"]}
    )
    assert blocked.status_code == 429


def test_email_can_be_used_once(client, new_user):
    user = new_user()
    body = {"email": user["email"], "password": "another-one", "diet": "veg", "city": "Pune"}
    assert client.post("/api/auth/signup", json=body).status_code == 409


def test_failed_sign_up_saves_nothing(client):
    body = {"email": "retry@example.com", "password": "correct-horse", "diet": "veg"}
    assert client.post("/api/auth/signup", json=body | {"city": "Paris"}).status_code == 422
    # If the first attempt had left a half-made account, this would say EMAIL_TAKEN.
    assert client.post("/api/auth/signup", json=body | {"city": "Pune"}).status_code == 201


def test_errors_never_repeat_the_password(client):
    body = {"email": "bad", "password": "zq7", "diet": "veg", "city": "Pune"}
    response = client.post("/api/auth/signup", json=body)
    assert response.status_code == 422
    assert "zq7" not in response.text


def test_passwords_and_tokens_are_not_stored_as_typed(client, new_user):
    user = new_user()
    token = user["headers"]["Authorization"].removeprefix("Bearer ")
    with db.transaction() as conn:
        stored = conn.execute(
            """SELECT u.password_hash, t.token_hash FROM users u
               JOIN tokens t ON t.user_id = u.id WHERE u.email = %s""",
            (user["email"],),
        ).fetchone()
    assert stored["password_hash"].startswith("$argon2id$")
    assert stored["token_hash"] != token


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer twg_fake"}])
def test_profile_needs_a_valid_token(client, headers):
    response = client.get("/api/profile", headers=headers)
    assert response.status_code == 401
    assert error_code(response) == "INVALID_TOKEN"


def test_logout_ends_only_that_token(client, new_user):
    user = new_user()
    mcp_token = client.post("/api/tokens", headers=user["headers"]).json()["token"]
    assert client.post("/api/auth/logout", headers=user["headers"]).status_code == 204
    assert client.get("/api/profile", headers=user["headers"]).status_code == 401
    mcp_headers = {"Authorization": f"Bearer {mcp_token}"}
    assert client.get("/api/profile", headers=mcp_headers).status_code == 200


def test_expired_token_is_rejected(client, new_user):
    user = new_user()
    with db.transaction() as conn:
        conn.execute(
            """UPDATE tokens SET expires_at = now() - interval '1 second'
               WHERE user_id = (SELECT id FROM users WHERE email = %s)""",
            (user["email"],),
        )
    assert client.get("/api/profile", headers=user["headers"]).status_code == 401


def test_changing_my_profile_does_not_change_yours(client, new_user):
    mine, yours = new_user(), new_user()
    client.patch("/api/profile", headers=mine["headers"], json={"diet": "jain"})
    assert client.get("/api/profile", headers=mine["headers"]).json()["diet"] == "jain"
    assert client.get("/api/profile", headers=yours["headers"]).json()["diet"] == "veg"


def test_changing_city_moves_the_address(client, new_user):
    user = new_user(city="Pune", address="12 FC Road")
    profile = client.patch(
        "/api/profile", headers=user["headers"], json={"city": "Bangalore"}
    ).json()
    assert profile["city"] == "Bengaluru"
    assert profile["address"] == "City centre, Bengaluru"
    assert 12 < profile["lat"] < 14


def test_location_must_be_inside_the_city(client, new_user):
    user = new_user(city="Pune")
    response = client.patch(
        "/api/profile", headers=user["headers"], json={"lat": 28.6, "lng": 77.2}
    )
    assert error_code(response) == "LOCATION_OUTSIDE_CITY"


@pytest.mark.parametrize(
    "written, stored",
    [
        (["groundnut"], ["peanut"]),
        (["Tree Nuts"], ["tree_nut"]),
        (["nuts"], ["peanut", "tree_nut"]),
        (["milk", "Dairy"], ["dairy"]),
        (["prawns"], ["shellfish"]),
    ],
)
def test_allergen_spellings(client, new_user, written, stored):
    user = new_user(allergens=written)
    assert client.get("/api/profile", headers=user["headers"]).json()["allergens"] == stored


def test_unknown_allergen_is_refused_not_ignored(client):
    body = {"diet": "veg", "allergens": ["sesame"], "city": "Pune"}
    response = client.post("/api/eval/token", json=body)
    assert response.status_code == 422
    assert error_code(response) == "UNKNOWN_ALLERGEN"


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
def test_eval_token_follows_the_brief(client, diet):
    body = {"diet": diet, "allergens": ["peanut", "tree_nut"], "city": "Chennai", "budget": 500}
    first = client.post("/api/eval/token", json=body)
    second = client.post("/api/eval/token", json=body)
    assert first.status_code == 200
    assert list(first.json()) == ["token"]
    assert first.json()["token"] != second.json()["token"]
    headers = {"Authorization": f"Bearer {first.json()['token']}"}
    profile = client.get("/api/profile", headers=headers).json()
    assert profile["diet"] == diet
    assert profile["allergens"] == ["peanut", "tree_nut"]
    assert profile["city"] == "Chennai"
    assert profile["default_budget"] == 500


def test_sample_intent_profiles_all_work(client):
    for intent in seed.read_json("intents.json"):
        response = client.post("/api/eval/token", json=intent["profile"])
        assert response.status_code == 200, (intent["id"], response.text)
