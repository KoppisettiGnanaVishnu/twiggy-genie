"""Group orders: friends add dishes to the host's cart through a secret link."""

import pytest

import seed

DISHES = [d for d in seed.read_json("dishes.json") if d["restaurant_id"] == "R001"]


def dish(has=None, without=(), veg_type="veg"):
    """The first dish of R001 (Bengaluru, open) that fits."""
    return next(
        d["id"] for d in DISHES
        if d["veg_type"] == veg_type and (has is None or has in d["allergens"])
        and not set(without) & set(d["allergens"])
    )


@pytest.fixture
def table(client):
    """A host with one dish in the cart, and a function that lets a friend join."""

    def start(diet="nonveg", allergens=()):
        profile = {"diet": diet, "allergens": list(allergens), "city": "Bengaluru"}
        token = client.post("/api/eval/token", json=profile).json()["token"]
        me = {"Authorization": f"Bearer {token}"}
        first = dish(without=allergens)
        client.post("/api/cart/items", json={"dish_id": first}, headers=me)
        started = client.post("/api/group", json={"host_name": "Asha"}, headers=me)
        code = started.json()["group"]["code"]

        def join(name="Ravi", diet="nonveg", allergens=()):
            body = {"name": name, "diet": diet, "allergens": list(allergens)}
            reply = client.post(f"/api/table/{code}/guests", json=body)
            assert reply.status_code == 201, reply.text
            return {"X-Guest": reply.json()["guest_id"]}

        return me, code, first, join

    return start


def pick(client, code, guest, dish_id, quantity=1):
    url = f"/api/table/{code}/picks/{dish_id}"
    return client.put(url, json={"quantity": quantity}, headers=guest)


def test_friends_fill_one_cart_and_only_the_host_can_order(client, table):
    me, code, first, join = table()
    ravi, meera = join("Ravi"), join("Meera")
    other = next(d["id"] for d in DISHES if d["id"] != first)
    assert pick(client, code, ravi, other, 2).json()["mine"] == {other: 2}
    assert pick(client, code, meera, first).json()["mine"] == {first: 1}
    view = client.get("/api/group", headers=me).json()
    assert {i["dish_id"]: i["quantity"] for i in view["cart"]["items"]} == {first: 2, other: 2}
    assert {(p["name"], p["dish_id"], p["quantity"]) for p in view["group"]["picks"]} == {
        ("Ravi", other, 2), ("Meera", first, 1)
    }
    # A guest can take back only their own share.
    assert pick(client, code, meera, first, 0).json()["mine"] == {}
    pick(client, code, meera, other, 0)
    cart = client.get("/api/cart", headers=me).json()
    assert {i["dish_id"]: i["quantity"] for i in cart["items"]} == {first: 1, other: 2}
    # Neither the link nor the guest id works as a login.
    for secret in (code, ravi["X-Guest"]):
        headers = {"Authorization": f"Bearer {secret}"}
        assert client.post("/api/orders/preview", headers=headers).status_code == 401


def test_a_dish_must_be_safe_for_the_friend_and_for_the_host(client, table):
    _, code, _, join = table(diet="veg", allergens=["peanut"])
    ravi = join(diet="nonveg", allergens=["tree_nut"])
    for unsafe, reason in [
        (dish(has="peanut", without=["tree_nut"]), "contains peanut"),
        (dish(has="tree_nut", without=["peanut"]), "tree"),
        (next(d["id"] for d in DISHES if d["veg_type"] != "veg"), "dish"),
    ]:
        reply = pick(client, code, ravi, unsafe)
        assert reply.status_code == 409 and reason in reply.json()["error"]["message"]
    menu = client.get(f"/api/table/{code}", headers=ravi).json()["menu"]
    assert len(menu) == len(DISHES) and any(d["can_order"] for d in menu)
    for d in menu:
        fine = d["veg_type"] == "veg" and not {"peanut", "tree_nut"} & set(d["allergens"])
        assert d["can_order"] is fine


def test_the_bill_must_be_shown_again_when_a_friend_adds_a_dish(client, table):
    me, code, first, join = table()
    preview = client.post("/api/orders/preview", headers=me).json()
    pick(client, code, join(), first)
    body = {"confirmation_id": preview["confirmation_id"]}
    reply = client.post("/api/orders", json=body, headers=me)
    assert reply.json()["error"]["code"] == "ORDER_CHANGED"


def test_the_link_ends_with_the_order(client, table):
    me, code, first, join = table()
    ravi = join()
    again = client.post("/api/group", json={"host_name": "Asha"}, headers=me).json()
    assert again["group"]["code"] == code  # the same link, not a second one
    preview = client.post("/api/orders/preview", headers=me).json()
    client.post("/api/orders", json={"confirmation_id": preview["confirmation_id"]}, headers=me)
    assert pick(client, code, ravi, first).json()["error"]["code"] == "GROUP_ENDED"
    assert client.get("/api/group", headers=me).json()["group"] is None


def test_strangers_and_private_details(client, table, new_user):
    _, code, first, join = table()
    seen = client.get(f"/api/table/{code}")
    assert seen.json()["host_name"] == "Asha" and seen.json()["menu"] == []
    assert "address" not in seen.text and "avoiding" not in seen.text
    ravi = join()
    assert ravi["X-Guest"] not in client.get(f"/api/table/{code}").text
    assert client.get("/api/table/made-up").status_code == 404
    assert pick(client, code, {"X-Guest": "made-up"}, first).status_code == 401
    assert pick(client, code, {}, first).status_code == 401
    # A guest of one table can't touch another.
    _, other_code, _, _ = table()
    assert pick(client, other_code, ravi, first).status_code == 401
    # A group needs a restaurant first.
    reply = client.post("/api/group", json={"host_name": "Dev"}, headers=new_user()["headers"])
    assert reply.json()["error"]["code"] == "EMPTY_CART"


def test_limits(client, table):
    me, code, first, join = table()
    ravi = join()
    assert pick(client, code, ravi, first, 11).status_code == 422
    # When the host lowers a quantity, the friend's share shrinks with it.
    pick(client, code, ravi, first, 5)
    client.patch(f"/api/cart/items/{first}", json={"quantity": 2}, headers=me)
    assert client.get(f"/api/table/{code}", headers=ravi).json()["mine"] == {first: 2}
    assert pick(client, code, ravi, first, 3).json()["items"][0]["quantity"] == 3
    for n in range(19):
        join(f"Friend {n}")
    body = {"name": "One too many", "diet": "veg"}
    assert client.post(f"/api/table/{code}/guests", json=body).status_code == 409
    assert client.post(f"/api/table/{code}/guests", json=body | {"name": "  "}).status_code == 422
