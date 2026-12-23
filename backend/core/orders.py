"""Preview, confirm, place, track and cancel.

An order needs two separate steps:
  1. preview_order shows the exact order and returns a confirmation id.
  2. place_order needs that id, and refuses if anything has changed since.
Above ₹2,000, place_order first refuses and gives a second id, so the user is asked again.
"""

import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from psycopg import Connection
from pydantic import BaseModel, Field

from .cart import Cart, lock_cart, view_cart
from .errors import TwiggyError
from .users import get_profile

ASK_AGAIN_ABOVE = 2000                       # rupees, including delivery
CONFIRMATION_LIFETIME = timedelta(minutes=10)

Status = Literal[
    "PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"
]
# The simulator: each status starts this many real seconds after the order is placed.
# It is faster than real life, so a whole delivery can be watched in six minutes.
SCHEDULE: dict[Status, int] = {
    "PLACED": 0, "ACCEPTED": 20, "PREPARING": 120, "OUT_FOR_DELIVERY": 240, "DELIVERED": 360,
}
CAN_CANCEL = ("PLACED", "ACCEPTED")


class Preview(BaseModel):
    confirmation_id: str = Field(description="Pass this to place_order after the user says yes.")
    expires_at: datetime
    cart: Cart
    address: str
    warnings: list[str] = Field(description="Tell the user about each of these.")
    will_ask_again: bool = Field(description="True if the total is above ₹2,000.")


class OrderItem(BaseModel):
    dish_id: str
    name: str
    price: int
    quantity: int


class StatusTime(BaseModel):
    status: Status
    at: datetime


class Order(BaseModel):
    id: str
    status: Status
    restaurant_name: str
    items: list[OrderItem]
    subtotal: int
    delivery_fee: int
    total: int
    address: str
    eta_minutes: int
    placed_at: datetime
    can_cancel: bool
    timeline: list[StatusTime] = Field(description="Statuses reached so far.")


class PlaceResult(BaseModel):
    placed: bool = Field(description="False means NO order was placed. Read the message.")
    message: str
    order: Order | None = None
    second_confirmation_id: str | None = Field(
        None,
        description="Only set when the total is above ₹2,000. Ask the user again, and pass this "
        "to place_order only if they say yes a second time.",
    )


def _ready_cart(conn: Connection, user_id: UUID) -> tuple[Cart, dict, str]:
    """Checks the cart again and returns it with the profile and a fingerprint.

    The fingerprint is a hash of everything the user agrees to. If the cart, a price,
    the address, the diet or an allergen changes, the fingerprint changes too.
    """
    cart = view_cart(conn, user_id)
    if not cart.items:
        raise TwiggyError("EMPTY_CART", "The cart is empty.", 409)
    if cart.problems:
        raise TwiggyError("CART_NOT_ORDERABLE", " ".join(cart.problems), 409)
    profile = get_profile(conn, user_id)
    shown = [cart.model_dump(), profile["address"], profile["lat"], profile["lng"], profile["diet"]]
    fingerprint = hashlib.sha256(json.dumps(shown, sort_keys=True).encode()).hexdigest()
    return cart, profile, fingerprint


def _create_confirmation(
    conn: Connection, user_id: UUID, fingerprint: str, is_second: bool
) -> tuple[str, datetime]:
    confirmation_id = "conf_" + secrets.token_urlsafe(16)
    expires_at = datetime.now(timezone.utc) + CONFIRMATION_LIFETIME
    conn.execute(
        """INSERT INTO confirmations (id, user_id, fingerprint, is_second, expires_at)
           VALUES (%s, %s, %s, %s, %s)""",
        (confirmation_id, user_id, fingerprint, is_second, expires_at),
    )
    return confirmation_id, expires_at


def preview_order(conn: Connection, user_id: UUID) -> Preview:
    cart, profile, fingerprint = _ready_cart(conn, user_id)
    confirmation_id, expires_at = _create_confirmation(conn, user_id, fingerprint, False)
    warnings = []
    budget = profile["default_budget"]
    if budget is not None and cart.total > budget:
        warnings.append(f"The total of ₹{cart.total} is above your usual budget of ₹{budget}.")
    if cart.total > ASK_AGAIN_ABOVE:
        warnings.append(f"The total is above ₹{ASK_AGAIN_ABOVE}, so you will be asked twice.")
    return Preview(
        confirmation_id=confirmation_id, expires_at=expires_at, cart=cart,
        address=profile["address"], warnings=warnings, will_ask_again=cart.total > ASK_AGAIN_ABOVE,
    )


def place_order(conn: Connection, user_id: UUID, confirmation_id: str) -> PlaceResult:
    # Locking the cart makes two place_order calls for one user run one after the other.
    lock_cart(conn, user_id)
    confirmation = conn.execute(
        """SELECT fingerprint, is_second, used_at IS NOT NULL AS used,
                  expires_at <= now() AS expired
           FROM confirmations WHERE id = %s AND user_id = %s""",
        (confirmation_id, user_id),
    ).fetchone()
    if confirmation is None:
        raise TwiggyError(
            "CONFIRMATION_INVALID", "That confirmation id is not valid. Call preview_order.", 409
        )
    if confirmation["used"]:
        raise TwiggyError(
            "CONFIRMATION_USED", "That confirmation id was already used. Nothing new was ordered.",
            409,
        )
    if confirmation["expired"]:
        raise TwiggyError(
            "CONFIRMATION_EXPIRED", "That confirmation id has expired. Call preview_order again.",
            409,
        )
    cart, profile, fingerprint = _ready_cart(conn, user_id)
    if fingerprint != confirmation["fingerprint"]:
        raise TwiggyError(
            "ORDER_CHANGED",
            "The cart, price, address or profile changed after the preview. "
            "Call preview_order again and show the user the new total.",
            409,
        )

    # Use up every open confirmation, so an older preview can't place a second order later.
    conn.execute(
        "UPDATE confirmations SET used_at = now() WHERE user_id = %s AND used_at IS NULL",
        (user_id,),
    )
    if cart.total > ASK_AGAIN_ABOVE and not confirmation["is_second"]:
        second_id, _ = _create_confirmation(conn, user_id, fingerprint, True)
        return PlaceResult(
            placed=False,
            message=f"NOT placed yet. The total is ₹{cart.total}, which is above "
            f"₹{ASK_AGAIN_ABOVE}. Ask the user to confirm this amount again.",
            second_confirmation_id=second_id,
        )

    order_id = "ORD-" + secrets.token_hex(4).upper()
    conn.execute(
        """INSERT INTO orders (id, user_id, confirmation_id, restaurant_id, restaurant_name,
                               address, subtotal, delivery_fee, total, eta_minutes)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (
            order_id, user_id, confirmation_id, cart.restaurant_id, cart.restaurant_name,
            profile["address"], cart.subtotal, cart.delivery_fee, cart.total, cart.eta_minutes,
        ),
    )
    conn.cursor().executemany(
        """INSERT INTO order_items (order_id, dish_id, name, price, quantity)
           VALUES (%s, %s, %s, %s, %s)""",
        [(order_id, i.dish_id, i.name, i.price, i.quantity) for i in cart.items],
    )
    conn.execute("DELETE FROM carts WHERE user_id = %s", (user_id,))
    return PlaceResult(
        placed=True, message=f"Order {order_id} is placed.",
        order=track_order(conn, user_id, order_id),
    )


def _status(age_seconds: float) -> Status:
    """The simulator. The status comes from the order's age, so it survives a restart."""
    return [status for status, starts in SCHEDULE.items() if age_seconds >= starts][-1]


def _build_order(row: dict, items: list[dict]) -> Order:
    end = row["cancelled_at"] or row["now"]
    age = max(0.0, (end - row["placed_at"]).total_seconds())
    timeline = [
        StatusTime(status=status, at=row["placed_at"] + timedelta(seconds=starts))
        for status, starts in SCHEDULE.items() if age >= starts
    ]
    status = _status(age)
    if row["cancelled_at"]:
        status = "CANCELLED"
        timeline.append(StatusTime(status=status, at=row["cancelled_at"]))
    return Order(
        **row, status=status, items=[OrderItem(**i) for i in items],
        can_cancel=status in CAN_CANCEL, timeline=timeline,
    )


def list_orders(conn: Connection, user_id: UUID, limit: int = 20) -> list[Order]:
    rows = conn.execute(
        "SELECT *, now() AS now FROM orders WHERE user_id = %s ORDER BY placed_at DESC LIMIT %s",
        (user_id, limit),
    ).fetchall()
    items = conn.execute(
        "SELECT * FROM order_items WHERE order_id = ANY(%s) ORDER BY dish_id",
        ([row["id"] for row in rows],),
    ).fetchall()
    return [_build_order(row, [i for i in items if i["order_id"] == row["id"]]) for row in rows]


def usual_dishes(conn: Connection, user_id: UUID) -> list[dict]:
    """The dishes this user has ordered most, for "your usual?"."""
    return conn.execute(
        """SELECT i.dish_id, i.name, o.restaurant_name, count(*) AS times_ordered
           FROM order_items i JOIN orders o ON o.id = i.order_id
           WHERE o.user_id = %s AND o.cancelled_at IS NULL
           GROUP BY i.dish_id, i.name, o.restaurant_name
           ORDER BY times_ordered DESC, max(o.placed_at) DESC LIMIT 3""",
        (user_id,),
    ).fetchall()


def track_order(conn: Connection, user_id: UUID, order_id: str | None = None) -> Order:
    """Without an id, returns the latest order."""
    if order_id is None:
        latest = list_orders(conn, user_id, limit=1)
        if latest:
            return latest[0]
        raise TwiggyError("ORDER_NOT_FOUND", "You have no orders yet.", 404)
    row = conn.execute(
        "SELECT *, now() AS now FROM orders WHERE id = %s AND user_id = %s",
        (order_id.strip().upper(), user_id),
    ).fetchone()
    if row is None:
        # Another user's order looks exactly like one that doesn't exist.
        raise TwiggyError("ORDER_NOT_FOUND", "You have no order with that id.", 404)
    items = conn.execute(
        "SELECT * FROM order_items WHERE order_id = %s ORDER BY dish_id", (row["id"],)
    ).fetchall()
    return _build_order(row, items)


def cancel_order(conn: Connection, user_id: UUID, order_id: str) -> Order:
    # The row stays locked until we finish, so two cancels can't overlap.
    conn.execute(
        "SELECT 1 FROM orders WHERE id = %s AND user_id = %s FOR UPDATE",
        (order_id.strip().upper(), user_id),
    )
    order = track_order(conn, user_id, order_id)
    if not order.can_cancel:
        raise TwiggyError(
            "CANNOT_CANCEL", f"This order is {order.status} and can't be cancelled.", 409
        )
    conn.execute("UPDATE orders SET cancelled_at = now() WHERE id = %s", (order.id,))
    return track_order(conn, user_id, order.id)
