"""Works out who is calling."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from core.errors import TwiggyError
from core.tokens import user_id_from_token
from db import transaction

_bearer = HTTPBearer(auto_error=False)


def current_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> str:
    if credentials is None:
        raise TwiggyError("INVALID_TOKEN", "Send your token as 'Authorization: Bearer ...'.", 401)
    return credentials.credentials


def current_user(token: Annotated[str, Depends(current_token)]) -> UUID:
    with transaction() as conn:
        return user_id_from_token(conn, token)


# The user always comes from the token. No route accepts a user id from the caller.
CurrentToken = Annotated[str, Depends(current_token)]
CurrentUser = Annotated[UUID, Depends(current_user)]
