import json
from concurrent.futures import ThreadPoolExecutor

import pytest

import db
import seed
from core import cart, catalogue, orders
from core.errors import TwiggyError
from core.users import create_eval_user, update_profile

RESTAURANTS = {r["id"]: r for r in seed.read_json("restaurants.json")}
DISHES = {d["id"]: d for d in seed.read_json("dishes.json")}


@pytest.fixture
def conn():
    """Each test's changes are undone at the end, unless the code saves them itself."""
    with db.transaction() as conn:
        yield conn
        conn.rollback()


def make_user(conn, diet="nonveg", allergens=(), city="Bengaluru", budget=None):
    return create_eval_user(
        conn, {"diet": diet, "allergens": list(allergens), "city": city, "default_budget": budget}
    )


def refused(code, function, *args, **kwargs):
    with pytest.raises(TwiggyError) as error:
        function(*args, **kwargs)
    assert error.value.code == code, error.value.message
    return error.value.message


def age_order(conn, order_id, seconds):
    conn.execute(
        "UPDATE orders SET placed_at = placed_at - make_interval(secs => %s) WHERE id = %s",
        (seconds, order_id),
    )


def count_orders(conn, user_id):
    row = conn.execute("SELECT count(*) AS n FROM orders WHERE user_id = %s", (user_id,))
    return row.fetchone()["n"]


# --- Cart -----------------------------------------------------------------------------------


def test_cart_totals_and_eta(conn):
    user = make_user(conn)
    cart.add_to_cart(conn, user, "D0001", 2)
    result = cart.add_to_cart(conn, user, "d0004")
    assert result.subtotal == DISHES["D0001"]["price"] * 2 + DISHES["D0004"]["price"]
    assert result.total == result.subtotal + 30
    etas = {d.id: d.eta_minutes for d in catalogue.get_menu(conn, user, "R001").dishes}
    assert result.eta_minutes == max(etas["D0001"], etas["D0004"])


def test_make_it_two_and_remove(conn):
    user = make_user(conn)
    cart.add_to_cart(conn, user, "D0001")
    assert cart.update_cart_item(conn, user, "D0001", 2).items[0].quantity == 2
    empty = cart.update_cart_item(conn, user, "D0001", 0)
    assert empty.items == [] and empty.total == 0
    refused("NOT_IN_CART", cart.update_cart_item, conn, user, "D0001", 1)


def test_quantity_cannot_creep_past_the_limit(conn):
    user = make_user(conn)
    cart.add_to_cart(conn, user, "D0001", 50)
    refused("BAD_QUANTITY", cart.add_to_cart, conn, user, "D0001", 1)


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
def test_every_unsafe_dish_in_a_restaurant_is_refused(conn, diet):
    allowed = {"veg": ["veg"], "jain": ["veg"], "eggetarian": ["veg", "egg"]}
    user = make_user(conn, diet, ["tree_nut"], "Mumbai")
    menu = [d for d in DISHES.values() if d["restaurant_id"] == "R020"]
    assert RESTAURANTS["R020"]["city"] == "Mumbai"
    for dish in menu:
        safe = (
            "tree_nut" not in dish["allergens"]
            and dish["veg_type"] in allowed.get(diet, ["veg", "egg", "nonveg"])
            and (diet != "jain" or dish["jain_friendly"])
        )
        if safe:
            cart.add_to_cart(conn, user, dish["id"])
        else:
            refused("UNSAFE_DISH", cart.add_to_cart, conn, user, dish["id"])


def test_closed_far_and_unknown_dishes_are_refused(conn):
    user = make_user(conn)
    closed = next(d["id"] for d in DISHES.values() if d["restaurant_id"] == "R013")
    far = next(d["id"] for d in DISHES.values() if d["restaurant_id"] == "R002")
    refused("RESTAURANT_CLOSED", cart.add_to_cart, conn, user, closed)
    refused("OUT_OF_AREA", cart.add_to_cart, conn, user, far)
    refused("DISH_NOT_FOUND", cart.add_to_cart, conn, user, "D9999")


def test_one_restaurant_per_cart(conn):
    user = make_user(conn)
    cart.add_to_cart(conn, user, "D0001")
    other = next(d["id"] for d in DISHES.values() if d["restaurant_id"] == "R007")
    refused("DIFFERENT_RESTAURANT", cart.add_to_cart, conn, user, other)


def test_no_peanuts_said_once_is_remembered_even_when_the_dish_is_refused(conn):
    user = make_user(conn, city="Mumbai")
    street_food = [d for d in DISHES.values() if d["restaurant_id"] == "R008"]
    bhel = next(d["id"] for d in street_food if d["name"].startswith("Bhel Puri"))
    vada = next(d["id"] for d in street_food if d["name"].startswith("Vada Pav"))
    refused("UNSAFE_DISH", cart.add_to_cart, conn, user, bhel, 1, ["peanuts"])
    conn.rollback()  # what the website does after an error
    refused("UNSAFE_DISH", cart.add_to_cart, conn, user, vada)
    assert cart.view_cart(conn, user).avoiding == ["peanut"]
    found = catalogue.search(conn, user, catalogue.SearchFilters(limit=20))
    assert not any("peanut" in d.allergens for r in found.restaurants for d in r.dishes)


# --- Preview and confirmation ---------------------------------------------------------------


def test_place_an_order(conn):
    user = make_user(conn)
    cart.add_to_cart(conn, user, "D0001", 2)
    preview = orders.preview_order(conn, user)
    assert count_orders(conn, user) == 0
    result = orders.place_order(conn, user, preview.confirmation_id)
    assert result.placed
    assert result.order.total == preview.cart.total
    assert result.order.address == "City centre, Bengaluru"
    assert result.order.status == "PLACED"
    assert cart.view_cart(conn, user).items == []


@pytest.mark.parametrize("fake", ["", "yes", "conf_fake", "' OR 1=1 --"])
def test_made_up_confirmation_ids_fail(conn, fake):
    user = make_user(conn)
    cart.add_to_cart(conn, user, "D0001")
    refused("CONFIRMATION_INVALID", orders.place_order, conn, user, fake)
    assert count_orders(conn, user) == 0


def test_confirmation_works_once(conn):
    user = make_user(conn)
    cart.add_to_cart(conn, user, "D0001")
    old = orders.preview_order(conn, user).confirmation_id
    new = orders.preview_order(conn, user).confirmation_id
    assert orders.place_order(conn, user, new).placed
    cart.add_to_cart(conn, user, "D0001")
    refused("CONFIRMATION_USED", orders.place_order, conn, user, new)
    refused("CONFIRMATION_USED", orders.place_order, conn, user, old)
    assert count_orders(conn, user) == 1


def test_confirmation_expires(conn):
    user = make_user(conn)
    cart.add_to_cart(conn, user, "D0001")
    confirmation_id = orders.preview_order(conn, user).confirmation_id
    conn.execute(
        "UPDATE confirmations SET expires_at = now() - interval '1 second' WHERE id = %s",
        (confirmation_id,),
    )
    refused("CONFIRMATION_EXPIRED", orders.place_order, conn, user, confirmation_id)


def test_confirmation_belongs_to_one_user(conn):
    mine, yours = make_user(conn), make_user(conn)
    cart.add_to_cart(conn, mine, "D0001")
    cart.add_to_cart(conn, yours, "D0001")
    confirmation_id = orders.preview_order(conn, mine).confirmation_id
    refused("CONFIRMATION_INVALID", orders.place_order, conn, yours, confirmation_id)


def change_quantity(conn, user):
    cart.update_cart_item(conn, user, "D0001", 2)


def change_address(conn, user):
    update_profile(conn, user, {"address": "221B Baker Street"})


def change_price(conn, user):
    conn.execute("UPDATE dishes SET price = price + 1 WHERE id = 'D0001'")


@pytest.mark.parametrize("change", [change_quantity, change_address, change_price])
def test_any_change_after_the_preview_needs_a_new_preview(conn, change):
    user = make_user(conn)
    cart.add_to_cart(conn, user, "D0001")
    confirmation_id = orders.preview_order(conn, user).confirmation_id
    change(conn, user)
    refused("ORDER_CHANGED", orders.place_order, conn, user, confirmation_id)
    assert count_orders(conn, user) == 0


def test_new_allergy_or_closing_after_the_preview_stops_the_order(conn):
    user = make_user(conn)
    cart.add_to_cart(conn, user, "D0004")  # Rava Upma: gluten and tree nuts
    confirmation_id = orders.preview_order(conn, user).confirmation_id
    update_profile(conn, user, {"allergens": ["gluten"]})
    refused("CART_NOT_ORDERABLE", orders.place_order, conn, user, confirmation_id)
    refused("CART_NOT_ORDERABLE", orders.preview_order, conn, user)
    update_profile(conn, user, {"allergens": []})
    conn.execute("UPDATE restaurants SET is_open = FALSE WHERE id = 'R001'")
    refused("CART_NOT_ORDERABLE", orders.place_order, conn, user, confirmation_id)


def test_empty_cart_cannot_be_previewed(conn):
    refused("EMPTY_CART", orders.preview_order, conn, make_user(conn))


# --- Budget ---------------------------------------------------------------------------------


@pytest.mark.parametrize("price, asks_again", [(1970, False), (1971, True)])
def test_exactly_2000_is_fine_but_2001_asks_again(conn, price, asks_again):
    conn.execute("UPDATE dishes SET price = %s WHERE id = 'D0001'", (price,))
    user = make_user(conn)
    cart.add_to_cart(conn, user, "D0001")
    preview = orders.preview_order(conn, user)
    assert preview.will_ask_again is asks_again
    first = orders.place_order(conn, user, preview.confirmation_id)
    assert first.placed is not asks_again


def test_above_2000_needs_a_second_yes(conn):
    user = make_user(conn)
    cart.add_to_cart(conn, user, "D0001", 10)
    first_id = orders.preview_order(conn, user).confirmation_id
    first = orders.place_order(conn, user, first_id)
    assert not first.placed and first.order is None
    assert count_orders(conn, user) == 0
    refused("CONFIRMATION_USED", orders.place_order, conn, user, first_id)
    assert orders.place_order(conn, user, first.second_confirmation_id).placed


def test_second_confirmation_does_not_cover_a_bigger_cart(conn):
    user = make_user(conn)
    cart.add_to_cart(conn, user, "D0001", 10)
    first_id = orders.preview_order(conn, user).confirmation_id
    second_id = orders.place_order(conn, user, first_id).second_confirmation_id
    cart.update_cart_item(conn, user, "D0001", 40)
    refused("ORDER_CHANGED", orders.place_order, conn, user, second_id)


def test_going_over_the_users_own_budget_gives_a_warning(conn):
    user = make_user(conn, budget=300)
    cart.add_to_cart(conn, user, "D0001")
    warnings = orders.preview_order(conn, user).warnings
    assert len(warnings) == 1 and "₹300" in warnings[0]


# --- Tracking and cancelling ----------------------------------------------------------------


@pytest.fixture
def placed(conn):
    user = make_user(conn)
    cart.add_to_cart(conn, user, "D0001")
    result = orders.place_order(conn, user, orders.preview_order(conn, user).confirmation_id)
    return user, result.order.id


def test_order_moves_through_every_status(conn, placed):
    user, order_id = placed
    seen, previous = [], 0
    for seconds in orders.SCHEDULE.values():
        age_order(conn, order_id, seconds - previous)
        previous = seconds
        seen.append(orders.track_order(conn, user).status)
    assert seen == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    assert len(orders.track_order(conn, user).timeline) == 5


def test_cancel_early_and_it_stays_cancelled(conn, placed):
    user, order_id = placed
    assert orders.cancel_order(conn, user, order_id).status == "CANCELLED"
    refused("CANNOT_CANCEL", orders.cancel_order, conn, user, order_id)
    age_order(conn, order_id, 0)
    assert orders.track_order(conn, user, order_id).status == "CANCELLED"


def test_cannot_cancel_once_cooking_starts(conn, placed):
    user, order_id = placed
    age_order(conn, order_id, 121)
    refused("CANNOT_CANCEL", orders.cancel_order, conn, user, order_id)


def test_orders_are_private(conn, placed):
    _, order_id = placed
    stranger = make_user(conn)
    refused("ORDER_NOT_FOUND", orders.track_order, conn, stranger, order_id)
    refused("ORDER_NOT_FOUND", orders.cancel_order, conn, stranger, order_id)
    assert orders.list_orders(conn, stranger) == []


def test_old_orders_keep_their_price(conn, placed):
    user, order_id = placed
    conn.execute("UPDATE dishes SET price = 1, name = 'Changed' WHERE id = 'D0001'")
    item = orders.track_order(conn, user, order_id).items[0]
    assert (item.price, item.name) == (DISHES["D0001"]["price"], DISHES["D0001"]["name"])


# --- Over HTTP ------------------------------------------------------------------------------


def test_whole_order_over_http(client, new_user):
    headers = new_user(diet="nonveg", city="Bengaluru")["headers"]
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001"}).is_success
    changed = client.patch("/api/cart/items/D0001", headers=headers, json={"quantity": 10})
    assert changed.json()["items"][0]["quantity"] == 10
    preview = client.post("/api/orders/preview", headers=headers).json()
    first = client.post(
        "/api/orders", headers=headers, json={"confirmation_id": preview["confirmation_id"]}
    )
    assert first.status_code == 202 and first.json()["placed"] is False
    second = client.post(
        "/api/orders", headers=headers,
        json={"confirmation_id": first.json()["second_confirmation_id"]},
    )
    assert second.status_code == 201
    order_id = second.json()["order"]["id"]
    assert [o["id"] for o in client.get("/api/orders", headers=headers).json()] == [order_id]
    cancelled = client.post(f"/api/orders/{order_id}/cancel", headers=headers)
    assert cancelled.json()["status"] == "CANCELLED"


def test_pressing_order_five_times_at_once_places_one_order(client, new_user):
    headers = new_user(diet="nonveg", city="Bengaluru")["headers"]
    client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001"})
    confirmation_id = client.post("/api/orders/preview", headers=headers).json()["confirmation_id"]

    def press(_):
        body = {"confirmation_id": confirmation_id}
        return client.post("/api/orders", headers=headers, json=body).status_code

    with ThreadPoolExecutor(5) as pool:
        codes = sorted(pool.map(press, range(5)))
    assert codes == [201, 409, 409, 409, 409]
    assert len(client.get("/api/orders", headers=headers).json()) == 1


def test_only_the_website_can_forget_an_allergen(client, new_user):
    headers = new_user(diet="nonveg", city="Bengaluru")["headers"]
    body = {"dish_id": "D0001", "exclude_allergens": ["peanuts"]}
    client.post("/api/cart/items", headers=headers, json=body)
    client.patch("/api/cart/items/D0001", headers=headers, json={"quantity": 0})
    assert client.get("/api/cart", headers=headers).json()["avoiding"] == ["peanut"]
    assert client.delete("/api/cart", headers=headers).status_code == 204
    assert client.get("/api/cart", headers=headers).json()["avoiding"] == []


@pytest.mark.parametrize(
    "method, path",
    [("GET", "/api/cart"), ("POST", "/api/cart/items"), ("POST", "/api/orders/preview"),
     ("POST", "/api/orders"), ("GET", "/api/orders"), ("GET", "/api/orders/ORD-1")],
)
def test_everything_needs_a_token(client, method, path):
    assert client.request(method, path, json={}).status_code == 401


def test_live_tracking_pushes_each_status(client, new_user):
    headers = new_user(city="Bengaluru", diet="nonveg")["headers"]
    client.post("/api/cart/items", json={"dish_id": "D0001"}, headers=headers)
    preview = client.post("/api/orders/preview", headers=headers).json()
    body = {"confirmation_id": preview["confirmation_id"]}
    order_id = client.post("/api/orders", json=body, headers=headers).json()["order"]["id"]
    with db.transaction() as conn:  # almost delivered, so the test only waits for the last step
        conn.execute(
            "UPDATE orders SET placed_at = now() - interval '358 seconds' WHERE id = %s", (order_id,)
        )
    stream = client.get(f"/api/orders/{order_id}/events", headers=headers).text
    seen = [json.loads(x[6:])["status"] for x in stream.splitlines() if x.startswith("data: ")]
    assert seen == ["OUT_FOR_DELIVERY", "DELIVERED"]
    other = new_user()["headers"]
    assert client.get(f"/api/orders/{order_id}/events", headers=other).status_code == 404
