"""Cart, preview, orders and live tracking."""

import time
from collections.abc import AsyncIterator
from uuid import UUID

import anyio
import anyio.to_thread
from fastapi import APIRouter, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from core import cart, orders
from core.cart import MAX_QUANTITY, Cart
from core.orders import Order, PlaceResult, Preview
from db import transaction

from .deps import CurrentUser

router = APIRouter(prefix="/api")

LIVE_SECONDS = 100    # below Vercel's limit for one request; the website then reconnects
LOOK_EVERY = 3        # seconds between looks at the order
FINISHED = ("DELIVERED", "CANCELLED")


class AddItem(BaseModel):
    dish_id: str = Field(max_length=20)
    quantity: int = Field(1, ge=1, le=MAX_QUANTITY)
    exclude_allergens: list[str] = Field([], max_length=20)


class ChangeItem(BaseModel):
    quantity: int = Field(ge=0, le=MAX_QUANTITY)


class PlaceOrder(BaseModel):
    confirmation_id: str = Field(max_length=100)


@router.get("/cart")
def view_cart(user_id: CurrentUser) -> Cart:
    with transaction() as conn:
        return cart.view_cart(conn, user_id)


@router.post("/cart/items")
def add_to_cart(body: AddItem, user_id: CurrentUser) -> Cart:
    with transaction() as conn:
        return cart.add_to_cart(conn, user_id, **body.model_dump())


@router.patch("/cart/items/{dish_id}")
def update_cart_item(dish_id: str, body: ChangeItem, user_id: CurrentUser) -> Cart:
    with transaction() as conn:
        return cart.update_cart_item(conn, user_id, dish_id, body.quantity)


@router.delete("/cart", status_code=204)
def clear_cart(user_id: CurrentUser) -> None:
    with transaction() as conn:
        cart.clear_cart(conn, user_id)


@router.post("/orders/preview")
def preview_order(user_id: CurrentUser) -> Preview:
    with transaction() as conn:
        return orders.preview_order(conn, user_id)


@router.post("/orders")
def place_order(body: PlaceOrder, user_id: CurrentUser, response: Response) -> PlaceResult:
    with transaction() as conn:
        result = orders.place_order(conn, user_id, body.confirmation_id)
    response.status_code = 201 if result.placed else 202
    return result


@router.get("/orders")
def list_orders(user_id: CurrentUser) -> list[Order]:
    with transaction() as conn:
        return orders.list_orders(conn, user_id)


@router.get("/orders/{order_id}")
def track_order(order_id: str, user_id: CurrentUser) -> Order:
    with transaction() as conn:
        return orders.track_order(conn, user_id, order_id)


@router.get("/orders/{order_id}/events")
def follow_order(order_id: str, user_id: CurrentUser) -> StreamingResponse:
    """Pushes the order each time its status changes (server-sent events)."""
    first = _load_order(user_id, order_id)  # a wrong id fails here, before the stream starts

    async def events() -> AsyncIterator[str]:
        order, shown = first, None
        stop_at = time.monotonic() + LIVE_SECONDS
        while time.monotonic() < stop_at:
            if order.status != shown:
                shown = order.status
                yield f"data: {order.model_dump_json()}\n\n"
            if shown in FINISHED:
                return
            await anyio.sleep(LOOK_EVERY)
            order = await anyio.to_thread.run_sync(_load_order, user_id, order_id)

    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    return StreamingResponse(events(), media_type="text/event-stream", headers=headers)


def _load_order(user_id: UUID, order_id: str) -> Order:
    with transaction() as conn:
        return orders.track_order(conn, user_id, order_id)


@router.post("/orders/{order_id}/cancel")
def cancel_order(order_id: str, user_id: CurrentUser) -> Order:
    with transaction() as conn:
        return orders.cancel_order(conn, user_id, order_id)
