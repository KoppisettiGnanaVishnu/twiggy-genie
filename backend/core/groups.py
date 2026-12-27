"""Group orders: friends open a secret link and add dishes to the host's cart.

A guest can only add and remove their own picks. They can't order, and they never see the host's
address or email. Every dish must be safe for the guest who picks it AND for the host, because it
goes through the host's cart like any other dish. If a friend changes the cart after the host saw
the bill, the confirmation no longer matches and place_order refuses.
"""

import secrets
from datetime import timedelta
from uuid import UUID

from psycopg import Connection
from pydantic import BaseModel, Field

from .cart import Cart, CartItem, add_to_cart, lock_cart, update_cart_item, view_cart
from .catalogue import ListedDish, load_dishes
from .diet import normalise_allergens, normalise_diet
from .errors import TwiggyError
from .safety import unsafe_reasons
from .users import allergens_to_avoid, get_profile

LINK_LIFETIME = timedelta(hours=6)
MAX_GUESTS = 20
MAX_PICK = 10  # of one dish, for one guest


class Pick(BaseModel):
    dish_id: str
    name: str = Field(description="The guest who picked it.")
    quantity: int


class Group(BaseModel):
    """What the host sees."""

    code: str
    guests: list[str]
    picks: list[Pick]


class HostView(BaseModel):
    group: Group | None
    cart: Cart


class Table(BaseModel):
    """What a guest sees. It has no address, no email and no allergies of other people."""

    host_name: str
    restaurant_name: str
    items: list[CartItem]
    total: int
    guests: list[str]
    picks: list[Pick]
    you: str | None = Field(None, description="The caller's name, once they have joined.")
    mine: dict[str, int] = Field({}, description="The caller's own picks: dish id and quantity.")
    menu: list[ListedDish] = []


def _guests_and_picks(conn: Connection, code: str) -> tuple[list[dict], list[dict]]:
    guests = conn.execute(
        "SELECT id, name FROM group_guests WHERE code = %s ORDER BY name", (code,)
    ).fetchall()
    # The host may have lowered a quantity since, so a pick never counts more than the cart has.
    picks = conn.execute(
        """SELECT p.guest_id, g.name, p.dish_id, least(p.quantity, c.quantity) AS quantity
           FROM group_picks p JOIN group_guests g ON g.id = p.guest_id
           JOIN cart_items c ON c.user_id = p.user_id AND c.dish_id = p.dish_id
           WHERE g.code = %s ORDER BY g.name, p.dish_id""",
        (code,),
    ).fetchall()
    return guests, picks


def start_group(conn: Connection, user_id: UUID, host_name: str) -> HostView:
    """Creates the link, or returns the one that is already open."""
    lock_cart(conn, user_id)
    conn.execute("DELETE FROM group_links WHERE user_id = %s AND expires_at <= now()", (user_id,))
    cart = view_cart(conn, user_id)
    if not cart.items:
        raise TwiggyError(
            "EMPTY_CART", "Add one dish first, so your friends know the restaurant.", 409
        )
    conn.execute(
        """INSERT INTO group_links (code, user_id, host_name, restaurant_id, expires_at)
           VALUES (%s, %s, %s, %s, now() + %s) ON CONFLICT (user_id) DO NOTHING""",
        (secrets.token_urlsafe(16), user_id, host_name, cart.restaurant_id, LINK_LIFETIME),
    )
    return host_view(conn, user_id)


def host_view(conn: Connection, user_id: UUID) -> HostView:
    cart = view_cart(conn, user_id)
    link = conn.execute(
        "SELECT code FROM group_links WHERE user_id = %s AND expires_at > now()", (user_id,)
    ).fetchone()
    if link is None:
        return HostView(group=None, cart=cart)
    guests, picks = _guests_and_picks(conn, link["code"])
    group = Group(
        code=link["code"], guests=[g["name"] for g in guests], picks=[Pick(**p) for p in picks]
    )
    return HostView(group=group, cart=cart)


def _open_link(conn: Connection, code: str) -> dict:
    link = conn.execute(
        "SELECT * FROM group_links WHERE code = %s AND expires_at > now()", (code,)
    ).fetchone()
    if link is None:
        raise TwiggyError(
            "GROUP_ENDED", "This group order has ended. It was placed, emptied or ran out of time.",
            404,
        )
    return link


def _guest(conn: Connection, code: str, guest_id: str) -> dict:
    guest = conn.execute(
        "SELECT * FROM group_guests WHERE id = %s AND code = %s", (guest_id, code)
    ).fetchone()
    if guest is None:
        raise TwiggyError("NOT_A_GUEST", "Join this group order first.", 401)
    return guest


def join(conn: Connection, code: str, name: str, diet: str, allergens: list[str]) -> str:
    """Returns the guest's secret id."""
    link = _open_link(conn, code)
    lock_cart(conn, link["user_id"])  # so two people joining at once can't pass the limit
    count = conn.execute(
        "SELECT count(*) AS n FROM group_guests WHERE code = %s", (code,)
    ).fetchone()["n"]
    if count >= MAX_GUESTS:
        raise TwiggyError("GROUP_FULL", f"This group order already has {MAX_GUESTS} guests.", 409)
    guest_id = secrets.token_urlsafe(16)
    conn.execute(
        "INSERT INTO group_guests (id, code, name, diet, allergens) VALUES (%s, %s, %s, %s, %s)",
        (guest_id, code, name, normalise_diet(diet), normalise_allergens(allergens)),
    )
    return guest_id


def _why_not(dish: dict, host: dict, guest: dict) -> list[str]:
    """One check for two people: the guest who eats it and the host whose order it is."""
    avoid = allergens_to_avoid(host) | set(guest["allergens"])
    reasons = unsafe_reasons(dish, {host["diet"], guest["diet"]}, avoid)
    return reasons if dish["is_open"] else [*reasons, "is closed now"]


def view_table(conn: Connection, code: str, guest_id: str | None) -> Table:
    link = _open_link(conn, code)
    cart = view_cart(conn, link["user_id"])
    guests, picks = _guests_and_picks(conn, code)
    host = get_profile(conn, link["user_id"])
    # The host may have emptied the cart and started again somewhere else.
    dishes = load_dishes(conn, "r.id = %s", cart.restaurant_id or link["restaurant_id"], host)
    table = Table(
        host_name=link["host_name"], restaurant_name=dishes[0]["restaurant_name"],
        items=cart.items, total=cart.total, guests=[g["name"] for g in guests],
        picks=[Pick(**p) for p in picks],
    )
    if guest_id:
        guest = _guest(conn, code, guest_id)
        table.you = guest["name"]
        table.mine = {p["dish_id"]: p["quantity"] for p in picks if p["guest_id"] == guest_id}
        for dish in dishes:
            why_not = _why_not(dish, host, guest)
            table.menu.append(ListedDish(**dish, can_order=not why_not, why_not=why_not))
        table.menu.sort(key=lambda d: (not d.can_order, -d.rating, d.id))
    return table


def set_pick(conn: Connection, code: str, guest_id: str, dish_id: str, quantity: int) -> Table:
    """Sets how many of a dish this guest wants. 0 takes their own pick back."""
    link = _open_link(conn, code)
    host_id = link["user_id"]
    lock_cart(conn, host_id)  # the host and other guests wait their turn
    guest = _guest(conn, code, guest_id)
    if not 0 <= quantity <= MAX_PICK:
        raise TwiggyError("BAD_QUANTITY", f"Quantity must be from 0 to {MAX_PICK}.", 422)
    in_cart = {item.dish_id: item.quantity for item in view_cart(conn, host_id).items}
    picked = conn.execute(
        "SELECT quantity FROM group_picks WHERE guest_id = %s AND dish_id = %s", (guest_id, dish_id)
    ).fetchone()
    before = min(picked["quantity"], in_cart.get(dish_id, 0)) if picked else 0

    if quantity > before:
        found = load_dishes(conn, "d.id = %s", dish_id, get_profile(conn, host_id))
        for dish in found:
            if reasons := unsafe_reasons(dish, {guest["diet"]}, set(guest["allergens"])):
                message = f"{dish['name']} {' and '.join(reasons)}."
                raise TwiggyError("UNSAFE_DISH", message, 409)
        add_to_cart(conn, host_id, dish_id, quantity - before)  # checks the host's rules
    elif quantity < before:
        update_cart_item(conn, host_id, dish_id, in_cart[dish_id] - before + quantity)

    if quantity == 0:
        conn.execute(
            "DELETE FROM group_picks WHERE guest_id = %s AND dish_id = %s", (guest_id, dish_id)
        )
    else:
        conn.execute(
            """INSERT INTO group_picks (guest_id, user_id, dish_id, quantity)
               VALUES (%s, %s, %s, %s)
               ON CONFLICT (guest_id, dish_id) DO UPDATE SET quantity = EXCLUDED.quantity""",
            (guest_id, host_id, dish_id, quantity),
        )
    return view_table(conn, code, guest_id)
