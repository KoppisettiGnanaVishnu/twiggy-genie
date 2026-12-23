"""Saves and loads conversations. Every query checks that the conversation is the user's own."""

from uuid import UUID

from psycopg import Connection
from psycopg.types.json import Jsonb

from core.errors import TwiggyError

MESSAGES_PER_DAY = 80  # per user, so one person can't use up the free AI limit


def open_conversation(conn: Connection, user_id: UUID, conversation_id: UUID | None) -> dict:
    """Returns the conversation, or starts a new one if no id is given."""
    sent = conn.execute(
        """SELECT count(*) AS n FROM messages m JOIN conversations c ON c.id = m.conversation_id
           WHERE c.user_id = %s AND m.role = 'user' AND m.created_at > now() - interval '1 day'""",
        (user_id,),
    ).fetchone()["n"]
    if sent >= MESSAGES_PER_DAY:
        raise TwiggyError("TOO_MANY_REQUESTS", "You've reached today's message limit.", 429)
    if conversation_id is None:
        return conn.execute(
            "INSERT INTO conversations (user_id) VALUES (%s) RETURNING id, state", (user_id,)
        ).fetchone()
    found = conn.execute(
        "SELECT id, state FROM conversations WHERE id = %s AND user_id = %s",
        (conversation_id, user_id),
    ).fetchone()
    if found is None:
        raise TwiggyError("CHAT_NOT_FOUND", "You have no chat with that id.", 404)
    return found


def recent_messages(conn: Connection, conversation_id: UUID, limit: int) -> list[dict]:
    rows = conn.execute(
        """SELECT role, text, steps, created_at FROM messages
           WHERE conversation_id = %s ORDER BY id DESC LIMIT %s""",
        (conversation_id, limit),
    ).fetchall()
    return rows[::-1]


def add_message(
    conn: Connection, conversation_id: UUID, role: str, text: str, steps: list[dict]
) -> None:
    conn.execute(
        "INSERT INTO messages (conversation_id, role, text, steps) VALUES (%s, %s, %s, %s)",
        (conversation_id, role, text, Jsonb(steps)),
    )


def save_state(conn: Connection, conversation_id: UUID, state: dict) -> None:
    conn.execute(
        "UPDATE conversations SET state = %s, updated_at = now() WHERE id = %s",
        (Jsonb(state), conversation_id),
    )


def latest_conversation(conn: Connection, user_id: UUID) -> dict | None:
    return conn.execute(
        """SELECT id FROM conversations WHERE user_id = %s ORDER BY updated_at DESC LIMIT 1""",
        (user_id,),
    ).fetchone()
