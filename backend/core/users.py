"""Accounts and profiles."""

from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from psycopg import Connection

from .diet import normalise_allergens, normalise_diet
from .errors import TwiggyError
from .geo import check_in_city, find_city

MAX_LOGIN_FAILURES = 10          # per email, in 15 minutes
MAX_EVAL_USERS_PER_HOUR = 500    # keeps the public test endpoint from filling the database

_hasher = PasswordHasher()
# Checked when the email doesn't exist, so both cases take the same time.
_DUMMY_HASH = _hasher.hash("not-a-real-password")


def _insert_profile(conn: Connection, user_id: UUID, profile: dict) -> None:
    city = find_city(conn, profile["city"])
    lat, lng = profile.get("lat"), profile.get("lng")
    if lat is None or lng is None:
        lat, lng = city["lat"], city["lng"]
    check_in_city(city, lat, lng)
    conn.execute(
        """INSERT INTO profiles (user_id, diet, allergens, city, address, lat, lng, default_budget)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
        (
            user_id,
            normalise_diet(profile["diet"]),
            normalise_allergens(profile["allergens"]),
            city["name"],
            profile.get("address") or f"City centre, {city['name']}",
            lat,
            lng,
            profile.get("default_budget"),
        ),
    )


def sign_up(conn: Connection, email: str, password: str, profile: dict) -> UUID:
    row = conn.execute(
        """INSERT INTO users (email, password_hash) VALUES (%s, %s)
           ON CONFLICT (email) DO NOTHING RETURNING id""",
        (email.strip().lower(), _hasher.hash(password)),
    ).fetchone()
    if row is None:
        raise TwiggyError("EMAIL_TAKEN", "An account with this email already exists.", 409)
    _insert_profile(conn, row["id"], profile)
    return row["id"]


def create_eval_user(conn: Connection, profile: dict) -> UUID:
    recent = conn.execute(
        "SELECT count(*) AS n FROM users WHERE is_eval AND created_at > now() - interval '1 hour'"
    ).fetchone()["n"]
    if recent >= MAX_EVAL_USERS_PER_HOUR:
        raise TwiggyError("TOO_MANY_REQUESTS", "Too many test users. Try again later.", 429)
    user_id = conn.execute("INSERT INTO users (is_eval) VALUES (TRUE) RETURNING id").fetchone()["id"]
    _insert_profile(conn, user_id, profile)
    return user_id


def check_login(conn: Connection, email: str, password: str) -> UUID | None:
    """Returns the user's id, or None if the email or password is wrong.

    It returns None instead of raising an error, because an error would undo the
    transaction and the failed attempt would not be counted.
    """
    email = email.strip().lower()
    failures = conn.execute(
        """SELECT count(*) AS n FROM login_failures
           WHERE email = %s AND failed_at > now() - interval '15 minutes'""",
        (email,),
    ).fetchone()["n"]
    if failures >= MAX_LOGIN_FAILURES:
        raise TwiggyError("TOO_MANY_REQUESTS", "Too many attempts. Try again in 15 minutes.", 429)

    user = conn.execute("SELECT id, password_hash FROM users WHERE email = %s", (email,)).fetchone()
    try:
        _hasher.verify(user["password_hash"] if user else _DUMMY_HASH, password)
        correct = user is not None
    except (VerificationError, InvalidHashError):
        correct = False

    if not correct:
        conn.execute("INSERT INTO login_failures (email) VALUES (%s)", (email,))
        return None
    conn.execute("DELETE FROM login_failures WHERE email = %s", (email,))
    return user["id"]


def get_profile(conn: Connection, user_id: UUID) -> dict:
    return conn.execute(
        """SELECT u.email, p.diet, p.allergens, p.city, p.address, p.lat, p.lng, p.default_budget,
                  coalesce(c.extra_allergens, '{}') AS extra_allergens
           FROM profiles p JOIN users u ON u.id = p.user_id
           LEFT JOIN carts c ON c.user_id = p.user_id
           WHERE p.user_id = %s""",
        (user_id,),
    ).fetchone()


def allergens_to_avoid(profile: dict) -> set[str]:
    """The saved allergens plus the ones mentioned for the current order."""
    return set(profile["allergens"]) | set(profile["extra_allergens"])


def update_profile(conn: Connection, user_id: UUID, changes: dict) -> dict:
    """Changes only the fields that were sent."""
    new = get_profile(conn, user_id) | changes
    city = find_city(conn, new["city"])
    if "city" in changes:
        # The old address and location belong to the old city.
        new["address"] = changes.get("address") or f"City centre, {city['name']}"
        new["lat"] = changes.get("lat", city["lat"])
        new["lng"] = changes.get("lng", city["lng"])
    check_in_city(city, new["lat"], new["lng"])
    conn.execute(
        """UPDATE profiles SET diet = %s, allergens = %s, city = %s, address = %s,
                  lat = %s, lng = %s, default_budget = %s
           WHERE user_id = %s""",
        (
            normalise_diet(new["diet"]), normalise_allergens(new["allergens"]), city["name"],
            new["address"], new["lat"], new["lng"], new["default_budget"], user_id,
        ),
    )
    return get_profile(conn, user_id)
