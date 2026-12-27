"""Group orders. The host uses their token. Guests only need the secret link."""

from typing import Annotated

from fastapi import APIRouter, Header
from pydantic import BaseModel, Field, StringConstraints

from core import groups
from core.groups import MAX_PICK, HostView, Table
from db import transaction

from .deps import CurrentUser

router = APIRouter(prefix="/api")

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
GuestId = Annotated[str | None, Header(alias="X-Guest", max_length=60)]


class Start(BaseModel):
    host_name: Name


class Join(BaseModel):
    name: Name
    diet: str = Field(max_length=20)
    allergens: list[str] = Field([], max_length=20)


class Joined(BaseModel):
    guest_id: str = Field(description="Send this as the X-Guest header.")


class SetPick(BaseModel):
    quantity: int = Field(ge=0, le=MAX_PICK)


@router.post("/group")
def start_group(body: Start, user_id: CurrentUser) -> HostView:
    with transaction() as conn:
        return groups.start_group(conn, user_id, body.host_name)


@router.get("/group")
def view_group(user_id: CurrentUser) -> HostView:
    with transaction() as conn:
        return groups.host_view(conn, user_id)


@router.get("/table/{code}")
def view_table(code: str, guest: GuestId = None) -> Table:
    with transaction() as conn:
        return groups.view_table(conn, code, guest)


@router.post("/table/{code}/guests", status_code=201)
def join_table(code: str, body: Join) -> Joined:
    with transaction() as conn:
        return Joined(guest_id=groups.join(conn, code, body.name, body.diet, body.allergens))


@router.put("/table/{code}/picks/{dish_id}")
def set_pick(code: str, dish_id: str, body: SetPick, guest: GuestId = None) -> Table:
    with transaction() as conn:
        return groups.set_pick(conn, code, guest or "", dish_id.strip().upper(), body.quantity)
