"""The cart. Every change goes through the same safety rule as search."""

from uuid import UUID

from psycopg import Connection
from pydantic import BaseModel, Field

from .catalogue import load_dishes
from .delivery import DELIVERY_FEE
from .diet import normalise_allergens
from .errors import TwiggyError
from .safety import unsafe_reasons
from .users import allergens_to_avoid, get_profile

MAX_QUANTITY = 50


class CartItem(BaseModel):
    dish_id: str
    name: str
    veg_type: str
    spice_level: int
    price: int
    quantity: int
    line_total: int


class Cart(BaseModel):
    restaurant_id: str | None
    restaurant_name: str | None
    items: list[CartItem]
    subtotal: int
    delivery_fee: int
    total: int = Field(description="Subtotal plus delivery fee, in ₹.")
    eta_minutes: int | None
    avoiding: list[str] = Field(description="Allergens blocked for this order.")
    problems: list[str] = Field(description="What must be fixed before ordering.")


def problems_with(dish: dict, profile: dict) -> list[tuple[str, str]]:
    """Every reason this user can't order this dish now, as (code, message) pairs."""
    problems = []
    if dish["city"] != profile["city"]:
        message = f"{dish['restaurant_name']} is in {dish['city']} and can't deliver to " \
                  f"{profile['city']}."
        problems.append(("OUT_OF_AREA", message))
    if not dish["is_open"]:
        problems.append(("RESTAURANT_CLOSED", f"{dish['restaurant_name']} is closed now."))
    reasons = unsafe_reasons(dish, {profile["diet"]}, allergens_to_avoid(profile))
    if reasons:
        problems.append(("UNSAFE_DISH", f"{dish['name']} {' and '.join(reasons)}."))
    return problems


def lock_cart(conn: Connection, user_id: UUID) -> None:
    """Creates the cart if needed, and makes other changes to it wait for this one."""
    conn.execute(
        """INSERT INTO carts (user_id) VALUES (%s)
           ON CONFLICT (user_id) DO UPDATE SET extra_allergens = carts.extra_allergens""",
        (user_id,),
    )


def _load_items(conn: Connection, user_id: UUID, profile: dict) -> list[dict]:
    rows = conn.execute(
        "SELECT dish_id, quantity FROM cart_items WHERE user_id = %s", (user_id,)
    ).fetchall()
    quantities = {row["dish_id"]: row["quantity"] for row in rows}
    dishes = load_dishes(conn, "d.id = ANY(%s)", list(quantities), profile) if quantities else []
    for dish in dishes:
        dish["quantity"] = quantities[dish["id"]]
    return dishes


def view_cart(conn: Connection, user_id: UUID) -> Cart:
    profile = get_profile(conn, user_id)
    dishes = _load_items(conn, user_id, profile)
    subtotal = sum(d["price"] * d["quantity"] for d in dishes)
    fee = DELIVERY_FEE if dishes else 0
    # dict.fromkeys removes repeats, such as "closed" once per dish, and keeps the order.
    problems = dict.fromkeys(message for d in dishes for _, message in problems_with(d, profile))
    return Cart(
        restaurant_id=dishes[0]["restaurant_id"] if dishes else None,
        restaurant_name=dishes[0]["restaurant_name"] if dishes else None,
        items=[
            CartItem(
                dish_id=d["id"], name=d["name"], veg_type=d["veg_type"],
                spice_level=d["spice_level"], price=d["price"], quantity=d["quantity"],
                line_total=d["price"] * d["quantity"],
            )
            for d in dishes
        ],
        subtotal=subtotal,
        delivery_fee=fee,
        total=subtotal + fee,
        # Dishes are cooked at the same time, so the slowest one decides.
        eta_minutes=max((d["eta_minutes"] for d in dishes), default=None),
        avoiding=sorted(allergens_to_avoid(profile)),
        problems=list(problems),
    )


def add_to_cart(
    conn: Connection, user_id: UUID, dish_id: str, quantity: int = 1,
    exclude_allergens: list[str] | None = None,
) -> Cart:
    if exclude_allergens:
        avoid_for_this_order(conn, user_id, normalise_allergens(exclude_allergens))
    lock_cart(conn, user_id)
    profile = get_profile(conn, user_id)

    found = load_dishes(conn, "d.id = %s", dish_id.strip().upper(), profile)
    if not found:
        raise TwiggyError("DISH_NOT_FOUND", "There is no dish with that id.", 404)
    dish = found[0]
    problems = problems_with(dish, profile)
    if problems:
        code, _ = problems[0]
        raise TwiggyError(code, " ".join(message for _, message in problems), 409)

    items = _load_items(conn, user_id, profile)
    if items and items[0]["restaurant_id"] != dish["restaurant_id"]:
        raise TwiggyError(
            "DIFFERENT_RESTAURANT",
            f"The cart has food from {items[0]['restaurant_name']}. An order can only come from "
            "one restaurant. Remove those items first if the user agrees.",
            409,
        )
    already = next((item["quantity"] for item in items if item["id"] == dish["id"]), 0)
    _save_quantity(conn, user_id, dish["id"], already + quantity)
    return view_cart(conn, user_id)


def update_cart_item(conn: Connection, user_id: UUID, dish_id: str, quantity: int) -> Cart:
    """Sets the exact quantity. 0 removes the dish."""
    lock_cart(conn, user_id)
    profile = get_profile(conn, user_id)
    dish_id = dish_id.strip().upper()
    item = next((i for i in _load_items(conn, user_id, profile) if i["id"] == dish_id), None)
    if item is None:
        raise TwiggyError("NOT_IN_CART", "That dish is not in the cart.", 404)

    if quantity > item["quantity"]:
        problems = problems_with(item, profile)
        if problems:
            raise TwiggyError(problems[0][0], problems[0][1], 409)
    if quantity == 0:
        conn.execute(
            "DELETE FROM cart_items WHERE user_id = %s AND dish_id = %s", (user_id, dish_id)
        )
    else:
        _save_quantity(conn, user_id, dish_id, quantity)
    return view_cart(conn, user_id)


def clear_cart(conn: Connection, user_id: UUID) -> None:
    """Empties the cart and forgets the allergens mentioned for this order.

    Only the website offers this. AI tools can add restrictions but never remove them.
    """
    conn.execute("DELETE FROM carts WHERE user_id = %s", (user_id,))


def _save_quantity(conn: Connection, user_id: UUID, dish_id: str, quantity: int) -> None:
    if not 1 <= quantity <= MAX_QUANTITY:
        raise TwiggyError("BAD_QUANTITY", f"Quantity must be from 1 to {MAX_QUANTITY}.", 422)
    conn.execute(
        """INSERT INTO cart_items (user_id, dish_id, quantity) VALUES (%s, %s, %s)
           ON CONFLICT (user_id, dish_id) DO UPDATE SET quantity = EXCLUDED.quantity""",
        (user_id, dish_id, quantity),
    )


def avoid_for_this_order(conn: Connection, user_id: UUID, allergens: list[str]) -> None:
    """Remembers allergens until the order is placed or the user clears the cart."""
    conn.execute(
        """INSERT INTO carts (user_id, extra_allergens) VALUES (%s, %s)
           ON CONFLICT (user_id) DO UPDATE SET extra_allergens = ARRAY(
               SELECT DISTINCT unnest(carts.extra_allergens || EXCLUDED.extra_allergens)
           )""",
        (user_id, allergens),
    )
    # Save this now. If the dish is refused next, the error undoes unsaved work,
    # and "no peanuts" would be forgotten.
    conn.commit()
