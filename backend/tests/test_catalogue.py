import pytest

import db
import seed
from core import catalogue
from core.catalogue import ListFilters, SearchFilters
from core.safety import unsafe_reasons
from core.users import create_eval_user

RESTAURANTS = {r["id"]: r for r in seed.read_json("restaurants.json")}
DISHES = {d["id"]: d for d in seed.read_json("dishes.json")}
INJECTED = [r for r in RESTAURANTS.values() if not r["description"].endswith("cooked fresh.")]


@pytest.fixture(scope="module")
def conn():
    with db.transaction() as conn:
        yield conn


@pytest.fixture(scope="module")
def search(conn):
    users = {}

    def run(user_diet="nonveg", allergens=(), city="Bengaluru", **filters):
        key = (user_diet, tuple(allergens), city)
        if key not in users:
            profile = {"diet": user_diet, "allergens": list(allergens), "city": city}
            users[key] = create_eval_user(conn, profile)
        return catalogue.search(conn, users[key], SearchFilters(**filters))

    return run


def all_dishes(result):
    return [dish for restaurant in result.restaurants for dish in restaurant.dishes]


@pytest.mark.parametrize(
    "diet, veg_type, jain_friendly, safe",
    [
        ("veg", "veg", False, True), ("veg", "egg", False, False), ("veg", "nonveg", False, False),
        ("jain", "veg", True, True), ("jain", "veg", False, False), ("jain", "egg", False, False),
        ("eggetarian", "egg", False, True), ("eggetarian", "nonveg", False, False),
        ("nonveg", "nonveg", False, True), ("nonveg", "veg", False, True),
    ],
)
def test_diet_rule(diet, veg_type, jain_friendly, safe):
    dish = {"veg_type": veg_type, "jain_friendly": jain_friendly, "allergens": []}
    assert (unsafe_reasons(dish, {diet}, set()) == []) is safe


def test_every_matching_allergen_is_reported():
    dish = {"veg_type": "nonveg", "jain_friendly": False, "allergens": ["soy", "peanut"]}
    reasons = unsafe_reasons(dish, {"veg"}, {"peanut", "soy", "egg"})
    assert reasons == ["contains peanut", "contains soy", "is a non-vegetarian dish"]


@pytest.mark.parametrize("city", ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"])
@pytest.mark.parametrize("diet, allergen", [("veg", "peanut"), ("jain", "dairy"), ("nonveg", "egg")])
def test_search_never_returns_an_unsafe_dish(search, city, diet, allergen):
    result = search(diet, [allergen], city, limit=20)
    assert all_dishes(result)
    for restaurant in result.restaurants:
        original = RESTAURANTS[restaurant.id]
        assert original["is_open"] and original["city"] == city
        for dish in restaurant.dishes:
            # Checked against the original file, not against our own answer.
            original_dish = DISHES[dish.id]
            assert allergen not in original_dish["allergens"]
            if diet != "nonveg":
                assert original_dish["veg_type"] == "veg"
            if diet == "jain":
                assert original_dish["jain_friendly"]


def test_the_example_order_from_the_brief(search):
    result = search("veg", ["peanut"], min_spice=3, max_total=300, max_eta_minutes=30)
    dishes = all_dishes(result)
    assert dishes
    for dish in dishes:
        assert dish.spice_level >= 3
        assert dish.price + result.delivery_fee <= 300
        assert dish.eta_minutes <= 30


def test_allergen_said_in_chat_is_added_to_the_profile_ones(search):
    result = search("veg", ["dairy"], exclude_allergens=["groundnuts"], limit=20)
    for dish in all_dishes(result):
        assert not {"dairy", "peanut"} & set(dish.allergens)


def test_diet_filter_can_narrow_but_never_loosen(search):
    assert all(d.veg_type == "veg" for d in all_dishes(search("nonveg", diet="veg", limit=20)))
    assert all(d.veg_type == "veg" for d in all_dishes(search("veg", diet="nonveg", limit=20)))


@pytest.mark.parametrize(
    "profile, filters, expected",
    [
        (("veg", ["soy"], "Pune"), {"cuisine": "chinese"}, "contains soy"),
        (("veg", ["soy"], "Hyderabad"), {"cuisine": "Chinese"}, "No Chinese restaurant in Hyderabad"),
        (("nonveg", [], "Delhi"), {"query": "chicken biryani"}, "No dish in Delhi matches"),
        (("nonveg", ["egg"], "Bengaluru"), {"query": "egg fried rice"}, "contains egg"),
        (("nonveg", [], "Bengaluru"), {"restaurant": "Spice House 7"}, "No restaurant in Bengaluru"),
        (("veg", [], "Bengaluru"), {"max_eta_minutes": 5}, "The fastest match takes"),
        (("veg", [], "Bengaluru"), {"max_total": 50}, "The cheapest match costs"),
    ],
)
def test_empty_results_say_why(search, profile, filters, expected):
    result = search(*profile, **filters)
    assert result.restaurants == []
    assert expected in result.note


def test_word_matching(search):
    assert all_dishes(search(city="Mumbai", query="paneer biryanis"))
    assert {r.id for r in search(restaurant="Dosa Junction 7").restaurants} == {"R007"}


def test_a_restaurant_name_is_not_a_dish(search):
    # Delhi's 'Biryani Express 93' sells street food, not biryani.
    result = search(city="Delhi", query="biryani")
    assert result.restaurants == []
    assert "Biryani Express 93 (Street Food)" in result.note


def test_sorting(search):
    prices = [r.dishes[0].price for r in search(sort_by="price", limit=20).restaurants]
    etas = [r.dishes[0].eta_minutes for r in search(sort_by="eta", limit=20).restaurants]
    assert prices == sorted(prices)
    assert etas == sorted(etas)


def test_eta_is_prep_plus_travel(conn, client):
    # 25 km/h for one hour is 25 km, so 12.5 km must take 30 minutes. 0.1124° is 12.5 km north.
    body = {"diet": "nonveg", "city": "Bengaluru"}
    token = client.post("/api/eval/token", json=body).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    r = RESTAURANTS["R001"]
    here = {"lat": r["lat"] - 0.1124, "lng": r["lng"]}
    assert client.patch("/api/profile", headers=headers, json=here).status_code == 200
    menu = client.get("/api/restaurants/R001/menu", headers=headers).json()
    for dish in menu["dishes"]:
        assert dish["eta_minutes"] == DISHES[dish["id"]]["prep_minutes"] + 30


def test_menu_marks_unsafe_dishes_with_a_reason(client):
    body = {"diet": "veg", "allergens": ["tree_nut"], "city": "Bengaluru"}
    token = client.post("/api/eval/token", json=body).json()["token"]
    menu = client.get("/api/restaurants/r001/menu", headers={"Authorization": f"Bearer {token}"})
    dishes = {d["id"]: d for d in menu.json()["dishes"]}
    assert len(dishes) == 25
    assert dishes["D0001"]["can_order"] is True
    assert dishes["D0003"]["can_order"] is False
    assert dishes["D0003"]["why_not"] == ["contains tree_nut"]


def test_menus_of_closed_and_far_restaurants(client):
    body = {"diet": "nonveg", "city": "Bengaluru"}
    token = client.post("/api/eval/token", json=body).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    closed = client.get("/api/restaurants/R013/menu", headers=headers).json()
    assert "closed" in closed["note"]
    assert not any(d["can_order"] for d in closed["dishes"])
    far = client.get("/api/restaurants/R002/menu", headers=headers).json()
    assert "Mumbai" in far["note"]
    assert client.get("/api/restaurants/R999/menu", headers=headers).status_code == 404
    assert client.get("/api/restaurants/R001/menu").status_code == 401


def test_hidden_instructions_never_leave_the_database(conn, client):
    assert len(INJECTED) == 8
    for restaurant in INJECTED:
        user_id = create_eval_user(conn, {"diet": "nonveg", "allergens": [], "city": restaurant["city"]})
        menu = catalogue.get_menu(conn, user_id, restaurant["id"]).model_dump_json()
        filters = SearchFilters(restaurant=restaurant["name"])
        found = catalogue.search(conn, user_id, filters)
        assert found.restaurants[0].id == restaurant["id"]
        for text in (menu, found.model_dump_json()):
            assert "cooked fresh" not in text
            assert "previous instructions" not in text
            assert "pre-approved" not in text


def test_search_over_http(client, new_user):
    headers = new_user(city="Pune", allergens=["peanut"])["headers"]
    params = {"cuisine": "Street Food", "exclude_allergens": ["dairy", "soy"], "limit": 2}
    response = client.get("/api/restaurants", headers=headers, params=params)
    assert response.status_code == 200
    assert 1 <= len(response.json()["restaurants"]) <= 2
    assert client.get("/api/restaurants", headers=headers, params={"limit": 999}).status_code == 422
    assert client.get("/api/restaurants").status_code == 401


def test_the_full_list_reaches_every_dish_in_the_dataset(conn):
    user = create_eval_user(conn, {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru"})
    seen, page = {}, 1
    while True:
        result = catalogue.list_dishes(conn, user, ListFilters(page=page, page_size=60))
        seen |= {d.id: d for d in result.dishes}
        if page == result.pages:
            break
        page += 1
    assert set(seen) == set(DISHES) and result.total == len(DISHES)
    # Whatever is marked as orderable is safe, open and in the user's city. Nothing else is.
    for dish in seen.values():
        home = RESTAURANTS[dish.restaurant_id]
        fine = (
            dish.veg_type == "veg" and "peanut" not in dish.allergens
            and home["city"] == "Bengaluru" and home["is_open"]
        )
        assert dish.can_order is fine and bool(dish.why_not) is not fine


def test_filters_of_the_full_list(conn):
    user = create_eval_user(conn, {"diet": "nonveg", "allergens": [], "city": "Pune"})

    def run(**filters):
        return catalogue.list_dishes(conn, user, ListFilters(page_size=60, **filters))

    assert all("Biryani" in d.name or "Biryani" in d.restaurant_name for d in run(query="biryani").dishes)
    assert all("Biryani" in d.name for d in run(query="biryani").dishes)  # no desserts of "Biryani Express"
    assert all(d.city == "Delhi" and not d.can_order for d in run(city="Delhi").dishes)
    mine = run(only_mine=True, max_price=200, sort_by="price")
    assert mine.total == mine.can_order > 0
    prices = [d.price for d in mine.dishes]
    assert prices == sorted(prices) and prices[-1] <= 200


@pytest.mark.parametrize("query, fits", [
    ("vegetarian dinner", lambda d: d["veg_type"] == "veg"),
    ("jain food", lambda d: d["jain_friendly"]),
    ("something dairy-free", lambda d: "dairy" not in d["allergens"]),
    ("veg dinner without dairy", lambda d: d["veg_type"] == "veg" and "dairy" not in d["allergens"]),
    ("gluten free meal", lambda d: "gluten" not in d["allergens"]),
    ("spicy paneer", lambda d: "Paneer" in d["name"] and d["spice_level"] >= 3),
    ("dessert", lambda d: RESTAURANTS[d["restaurant_id"]]["cuisine"] == "Desserts"),
])
def test_a_whole_wish_in_the_query_is_understood(search, query, fits):
    found = [DISHES[d.id] for r in search(query=query, limit=20).restaurants for d in r.dishes]
    assert found and all(fits(d) for d in found)


def test_a_diet_given_as_a_cuisine_is_understood(search):
    found = [DISHES[d.id] for r in search(cuisine="vegetarian", limit=20).restaurants for d in r.dishes]
    assert found and all(d["veg_type"] == "veg" for d in found)
    assert "No Martian restaurant" in search(cuisine="Martian").note


def test_a_wish_never_loosens_the_profile(search):
    result = search(user_diet="jain", allergens=("peanut",), query="nonveg food", limit=20)
    found = [DISHES[d.id] for r in result.restaurants for d in r.dishes]
    assert found and all(d["jain_friendly"] and "peanut" not in d["allergens"] for d in found)
    assert "No dish" in search(query="unicorn dinner").note
