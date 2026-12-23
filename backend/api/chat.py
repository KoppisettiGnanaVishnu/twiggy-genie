"""Genie's chat, streamed to the website as it happens (server-sent events)."""

import json
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StringConstraints

from db import transaction
from genie import store
from genie.agent import reply_to

from .deps import CurrentToken, CurrentUser

router = APIRouter(prefix="/api/chat")


class ChatMessage(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    conversation_id: UUID | None = Field(None, description="Leave out to start a new chat.")


@router.post("")
def send_message(body: ChatMessage, token: CurrentToken, user_id: CurrentUser) -> StreamingResponse:
    with transaction() as conn:
        conversation = store.open_conversation(conn, user_id, body.conversation_id)

    async def events() -> AsyncIterator[str]:
        async for event in reply_to(token, user_id, conversation, body.message):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    # The headers stop anything in between from holding the stream back.
    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    return StreamingResponse(events(), media_type="text/event-stream", headers=headers)


@router.get("")
def latest_chat(user_id: CurrentUser) -> dict:
    """The user's latest chat, so that refreshing the page doesn't lose it."""
    with transaction() as conn:
        conversation = store.latest_conversation(conn, user_id)
        if conversation is None:
            return {"conversation_id": None, "messages": []}
        messages = store.recent_messages(conn, conversation["id"], 100)
    return {"conversation_id": conversation["id"], "messages": messages}
