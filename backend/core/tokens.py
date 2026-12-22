"""Bearer tokens: long random strings that prove which user is calling."""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

from psycopg import Connection

from .errors import TwiggyError

LIFETIME = {"web": timedelta(days=30), "mcp": timedelta(days=60), "eval": timedelta(days=7)}


def _hash(token: str) -> str:
    # A fast hash is fine here. Tokens are 256 random bits, so unlike passwords
    # they can't be guessed from a list.
    return hashlib.sha256(token.encode()).hexdigest()


def create_token(conn: Connection, user_id: UUID, kind: str) -> str:
    """Returns the real token. This is the only time it exists outside the caller."""
    token = "twg_" + secrets.token_urlsafe(32)
    conn.execute(
        "INSERT INTO tokens (token_hash, user_id, kind, expires_at) VALUES (%s, %s, %s, %s)",
        (_hash(token), user_id, kind, datetime.now(timezone.utc) + LIFETIME[kind]),
    )
    return token


def user_id_from_token(conn: Connection, token: str) -> UUID:
    row = conn.execute(
        "SELECT user_id FROM tokens WHERE token_hash = %s AND expires_at > now()",
        (_hash(token),),
    ).fetchone()
    if row is None:
        raise TwiggyError("INVALID_TOKEN", "This token is missing, wrong or expired.", 401)
    return row["user_id"]


def delete_token(conn: Connection, token: str) -> None:
    conn.execute("DELETE FROM tokens WHERE token_hash = %s", (_hash(token),))
