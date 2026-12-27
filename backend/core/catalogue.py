"""Searching restaurants and reading menus.

Restaurant descriptions are never read here. Some contain hidden instructions
for AI agents, and text that is never loaded can't trick anyone.
"""

import re
from collections import Counter
from difflib import get_close_matches
from typing import Annotated, Literal
from uuid import UUID

from psycopg import Connection
from pydantic import BaseModel, Field

from .delivery import DELIVERY_FEE, travel_minutes
from .diet import allergens_named, diet_named, normalise_allergens, normalise_diet
from .errors import TwiggyError
from .geo import distance_km
from .safety import unsafe_reasons
from .users import allergens_to_avoid, get_profile

DISHES_PER_RESTAURANT = 4

Spice = Annotated[int, Field(ge=0, le=5)]


class SearchFilters(BaseModel):
    query: str | None = Field(
        None, max_length=100,
        description="Words from a dish name, such as 'paneer biryani'.",
    )
    restaurant: str | None = Field(
        None, max_length=100,
        description="Words from a restaurant name. A name says nothing about the food: "
        "'Dosa Junction 7' sells desserts.",
    )
    cuisine: str | None = Field(
        None, max_length=50,
        description="Biryani, Chinese, Desserts, Healthy, North Indian, Seafood, "
        "South Indian or Street Food.",
    )
    diet: str | None = Field(
        None, max_length=30,
        description="veg, jain, eggetarian or nonveg. Narrows the user's saved diet. "
        "It can never loosen it.",
    )
    exclude_allergens: list[str] = Field(
        [], max_length=20,
        description="Allergens to avoid, on top of the ones saved in the profile.",
    )
    max_price: int | None = Field(None, gt=0, description="Highest menu price of one dish, in ₹.")
    max_total: int | None = Field(
        None, gt=0,
        description="Highest final cost of one dish including the delivery fee, in ₹. "
        "Use this when the user gives a spending limit, such as 'under 300'.",
    )
    min_rating: float | None = Field(None, ge=0, le=5, description="Lowest restaurant rating.")
    max_eta_minutes: int | None = Field(None, gt=0, description="Longest delivery time.")
    min_spice: Spice | None = Field(None, description="0 is not spicy, 5 is hottest. Spicy is 3+.")
    max_spice: Spice | None = Field(None, description="Mild is 0 to 1.")
    sort_by: Literal["rating", "price", "eta"] = "rating"
    limit: int = Field(5, ge=1, le=20, description="How many restaurants to return.")


class Dish(BaseModel):
    id: str = Field(description="Use this id to order. Dish names can repeat.")
    name: str
    price: int
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    rating: float
    prep_minutes: int
    eta_minutes: int = Field(description="Preparation plus travel to the user's address.")


class MenuDish(Dish):
    can_order: bool
    why_not: list[str] = Field(description="Why this user can't order it. Empty if they can.")


class Restaurant(BaseModel):
    id: str
    name: str
    cuisine: str
    city: str
    rating: float
    open_hours: str
    is_open: bool
    distance_km: float


class RestaurantMatch(Restaurant):
    dishes: list[Dish]
    more_dishes: int = Field(description="Matching dishes not shown here. See get_menu.")


class SearchResult(BaseModel):
    restaurants: list[RestaurantMatch]
    delivery_fee: int
    dishes_checked: int = Field(description="Dishes checked against diet and allergens.")
    dishes_removed: dict[str, int] = Field(description="Removed as unsafe, counted by reason.")
    note: str | None = Field(description="If nothing matched, the reason why.")


class Menu(BaseModel):
    restaurant: Restaurant
    dishes: list[MenuDish]
    delivery_fee: int
    note: str | None = Field(description="Set if this restaurant can't deliver to the user now.")


class ListedDish(MenuDish):
    restaurant_id: str
    restaurant_name: str
    cuisine: str
    city: str


class ListFilters(BaseModel):
    """For looking through the whole catalogue, including what the user can't order."""

    query: str = Field("", max_length=100, description="Words from a dish or restaurant name.")
    cuisine: str = Field("", max_length=50)
    city: str = Field("", max_length=50)
    max_price: int | None = Field(None, gt=0)
    max_eta_minutes: int | None = Field(None, gt=0)
    only_mine: bool = Field(False, description="Only dishes this user can order now.")
    sort_by: Literal["rating", "price", "eta"] = "rating"
    page: int = Field(1, ge=1, le=1000)
    page_size: int = Field(24, ge=1, le=60)


class DishList(BaseModel):
    dishes: list[ListedDish]
    total: int = Field(description="Dishes that match, on every page together.")
    can_order: int = Field(description="How many of them this user can order now.")
    pages: int


def load_dishes(conn: Connection, where: str, value: str | list[str], address: dict) -> list[dict]:
    """Loads dishes with their restaurant's details. `where` is fixed text from this file."""
    rows = conn.execute(
        f"""SELECT d.id, d.name, d.price, d.veg_type, d.jain_friendly, d.spice_level,
                   d.allergens, d.rating, d.prep_minutes,
                   r.id AS restaurant_id, r.name AS restaurant_name, r.cuisine, r.city,
                   r.rating AS restaurant_rating, r.open_hours, r.is_open, r.lat, r.lng
            FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id
            WHERE {where} ORDER BY d.id""",
        (value,),
    ).fetchall()
    for row in rows:
        row["eta_minutes"] = row["prep_minutes"] + travel_minutes(row, address)
    return rows


def _restaurant_fields(row: dict, address: dict) -> dict:
    km = distance_km(row["lat"], row["lng"], address["lat"], address["lng"])
    return {
        "id": row["restaurant_id"],
        "name": row["restaurant_name"],
        "cuisine": row["cuisine"],
        "city": row["city"],
        "rating": row["restaurant_rating"],
        "open_hours": row["open_hours"],
        "is_open": row["is_open"],
        "distance_km": round(km, 1),
    }


def _matches_words(name: str, query: str) -> bool:
    """Every word in the query must start a word in the name.

    'biryanis' finds 'Biryani', but '7' does not find 'Dosa Cafe 78'.
    """
    name_words = name.lower().replace("(", " ").replace(")", " ").split()
    for word in query.lower().replace(",", " ").split():
        if word.isdigit():
            found = word in name_words
        else:
            singular = word[:-1] if word.endswith("s") and len(word) > 3 else word
            found = any(name_word.startswith(singular) for name_word in name_words)
        if not found:
            return False
    return True


# Words that describe a wish but are never part of a dish name.
_FILLER = {
    "food", "dish", "dishes", "meal", "meals", "dinner", "lunch", "breakfast", "snack", "snacks",
    "something", "some", "any", "a", "good", "nice", "tasty", "light", "for", "with", "me",
}


def _read_wish(query: str) -> tuple[str, set[str], set[str], bool]:
    """Splits 'spicy vegetarian dinner, dairy-free' into what it says.

    Returns the words left for a name, the diets, the allergens to avoid, and whether it must be
    spicy. Assistants often put a whole wish in `query`. Diets and allergens found here are only
    ever added, so a wish can make a search stricter but never looser.
    """
    diets, allergens, left, spicy = set(), set(), [], False
    wish = re.sub(r"[ -]free\b", "-free", query.lower())
    wish = re.sub(r"\b(?:without|no) ([\w-]+)", r"\1-free", wish)
    for word in re.findall(r"[\w-]+", wish):
        blocked = allergens_named(word.removesuffix("-free")) if word.endswith("-free") else []
        if blocked:
            allergens.update(blocked)
        elif diet := diet_named(word):
            diets.add(diet)
        elif word == "spicy":
            spicy = True
        elif word not in _FILLER:
            left.append(word)
    return " ".join(left), diets, allergens, spicy


def _list_restaurants(dishes: list[dict]) -> str:
    """'Dosa Cafe 8 (Street Food), ...' for up to three restaurants."""
    names = {d["restaurant_name"]: d["cuisine"] for d in dishes}
    return ", ".join(f"{name} ({cuisine})" for name, cuisine in list(names.items())[:3])


def search(conn: Connection, user_id: UUID, filters: SearchFilters) -> SearchResult:
    """Applies one filter at a time, so we can say exactly which one left nothing."""
    profile = get_profile(conn, user_id)
    city = profile["city"]
    diets = {profile["diet"]}
    if filters.diet:
        diets.add(normalise_diet(filters.diet))
    allergens = allergens_to_avoid(profile) | set(normalise_allergens(filters.exclude_allergens))

    dishes = load_dishes(conn, "r.city = %s", city, profile)
    cuisines = ", ".join(sorted({d["cuisine"] for d in dishes}))
    checked, removed = 0, Counter()

    def result(note: str | None, restaurants: list[RestaurantMatch] | None = None) -> SearchResult:
        return SearchResult(
            restaurants=restaurants or [], delivery_fee=DELIVERY_FEE,
            dishes_checked=checked, dishes_removed=dict(removed), note=note,
        )

    if filters.restaurant:
        found = [d for d in dishes if _matches_words(d["restaurant_name"], filters.restaurant)]
        if not found:
            names = list({d["restaurant_name"] for d in dishes})
            close = get_close_matches(filters.restaurant, names, n=3)
            similar = _list_restaurants([d for d in dishes if d["restaurant_name"] in close])
            hint = f" Similar names: {similar}." if similar else ""
            return result(f"No restaurant in {city} is called '{filters.restaurant}'.{hint}")
        dishes = found

    if filters.query:
        found = [d for d in dishes if _matches_words(d["name"], filters.query)]
        if not found:  # perhaps it is a wish, such as "vegetarian dinner" or "chinese food"
            name, more_diets, more_allergens, spicy = _read_wish(filters.query)
            found = [d for d in dishes if _matches_words(d["name"], name)] or [
                d for d in dishes if _matches_words(d["cuisine"], name)
            ]
            if found:
                diets |= more_diets
                allergens |= more_allergens
                if spicy:
                    filters = filters.model_copy(update={"min_spice": max(3, filters.min_spice or 0)})
        if not found:
            # Say so if the words are a restaurant's name, but never mix the two up:
            # 'biryani' must not return a chicken roll from 'Biryani Express'.
            named = [d for d in dishes if _matches_words(d["restaurant_name"], filters.query)]
            hint = f" Restaurants with that name: {_list_restaurants(named)}." if named else ""
            return result(
                f"No dish in {city} matches '{filters.query}'.{hint} Cuisines here: {cuisines}."
            )
        dishes = found

    if filters.cuisine:
        found = [d for d in dishes if d["cuisine"].lower() == filters.cuisine.strip().lower()]
        if not found:  # perhaps it isn't a cuisine at all, such as "vegetarian"
            name, more_diets, more_allergens, spicy = _read_wish(filters.cuisine)
            if not name and not spicy:
                found = dishes
                diets |= more_diets
                allergens |= more_allergens
        dishes = found
        if not dishes:
            return result(f"No {filters.cuisine} restaurant in {city} matches. Cuisines here: {cuisines}.")

    dishes = [d for d in dishes if d["is_open"]]
    if not dishes:
        return result("The restaurants that match are closed now.")

    checked = len(dishes)
    safe = []
    for dish in dishes:
        reasons = unsafe_reasons(dish, diets, allergens)
        removed.update(reasons)
        if not reasons:
            safe.append(dish)
    dishes = safe
    if not dishes:
        why = ", ".join(f"{count} because it {reason}" for reason, count in removed.most_common())
        return result(f"All {checked} matching dishes are unsafe for this user: {why}.")

    # The remaining filters are preferences. Each has a test and an explanation.
    f = filters
    steps = [
        (f.min_spice, lambda d: d["spice_level"] >= f.min_spice,
         lambda: f"The spiciest match is level {max(d['spice_level'] for d in dishes)} of 5."),
        (f.max_spice, lambda d: d["spice_level"] <= f.max_spice,
         lambda: f"The mildest match is level {min(d['spice_level'] for d in dishes)} of 5."),
        (f.min_rating, lambda d: d["restaurant_rating"] >= f.min_rating,
         lambda: f"The best-rated match has {max(d['restaurant_rating'] for d in dishes)}."),
        (f.max_price, lambda d: d["price"] <= f.max_price,
         lambda: f"The cheapest match costs ₹{min(d['price'] for d in dishes)}."),
        (f.max_total, lambda d: d["price"] + DELIVERY_FEE <= f.max_total,
         lambda: f"The cheapest match costs ₹{min(d['price'] for d in dishes) + DELIVERY_FEE} "
                 "with delivery."),
        (f.max_eta_minutes, lambda d: d["eta_minutes"] <= f.max_eta_minutes,
         lambda: f"The fastest match takes {min(d['eta_minutes'] for d in dishes)} minutes."),
    ]
    for wanted, passes, explain in steps:
        if wanted is None:
            continue
        kept = [d for d in dishes if passes(d)]
        if not kept:
            return result(f"Safe dishes were found, but none fit every filter. {explain()}")
        dishes = kept

    sort_keys = {
        "rating": lambda d: (-d["rating"], d["eta_minutes"], d["price"], d["id"]),
        "price": lambda d: (d["price"], -d["rating"], d["eta_minutes"], d["id"]),
        "eta": lambda d: (d["eta_minutes"], -d["rating"], d["price"], d["id"]),
    }
    dishes.sort(key=sort_keys[f.sort_by])

    # Group by restaurant. The restaurant with the best dish comes first.
    groups: dict[str, list[dict]] = {}
    for dish in dishes:
        groups.setdefault(dish["restaurant_id"], []).append(dish)
    restaurants = [
        RestaurantMatch(
            **_restaurant_fields(group[0], profile),
            dishes=[Dish(**dish) for dish in group[:DISHES_PER_RESTAURANT]],
            more_dishes=max(0, len(group) - DISHES_PER_RESTAURANT),
        )
        for group in list(groups.values())[: f.limit]
    ]
    return result(None, restaurants)


def get_menu(conn: Connection, user_id: UUID, restaurant_id: str) -> Menu:
    """Shows every dish. Unsafe ones are marked, not hidden, so the user can see why."""
    profile = get_profile(conn, user_id)
    dishes = load_dishes(conn, "r.id = %s", restaurant_id.strip().upper(), profile)
    if not dishes:
        raise TwiggyError("RESTAURANT_NOT_FOUND", "There is no restaurant with that id.", 404)

    first = dishes[0]
    note = None
    if first["city"] != profile["city"]:
        note = f"This restaurant is in {first['city']}. It can't deliver to {profile['city']}."
    elif not first["is_open"]:
        note = "This restaurant is closed and can't take orders."

    menu_dishes = []
    for dish in dishes:
        why_not = unsafe_reasons(dish, {profile["diet"]}, allergens_to_avoid(profile))
        menu_dishes.append(MenuDish(**dish, can_order=not why_not and note is None, why_not=why_not))
    return Menu(
        restaurant=Restaurant(**_restaurant_fields(first, profile)),
        dishes=menu_dishes, delivery_fee=DELIVERY_FEE, note=note,
    )


def list_dishes(conn: Connection, user_id: UUID, filters: ListFilters) -> DishList:
    """The whole catalogue, page by page. Every dish has the reasons it can't be ordered."""
    profile = get_profile(conn, user_id)
    avoid = allergens_to_avoid(profile)
    if filters.city:
        rows = load_dishes(conn, "r.city = %s", filters.city, profile)
    else:
        rows = load_dishes(conn, "r.city <> %s", "", profile)

    f, found = filters, []
    for row in rows:
        if f.query and not (
            _matches_words(row["name"], f.query) or _matches_words(row["restaurant_name"], f.query)
        ):
            continue
        if f.cuisine and row["cuisine"].lower() != f.cuisine.strip().lower():
            continue
        if f.max_price and row["price"] > f.max_price:
            continue
        near = row["city"] == profile["city"]
        if f.max_eta_minutes and not (near and row["eta_minutes"] <= f.max_eta_minutes):
            continue
        why_not = unsafe_reasons(row, {profile["diet"]}, avoid)
        if not near:
            why_not.append(f"is in {row['city']}")
        elif not row["is_open"]:
            why_not.append("is closed now")
        if f.only_mine and why_not:
            continue
        found.append(row | {"can_order": not why_not, "why_not": why_not})

    keys = {
        "rating": lambda d: (-d["rating"], d["price"], d["id"]),
        "price": lambda d: (d["price"], -d["rating"], d["id"]),
        "eta": lambda d: (d["eta_minutes"], -d["rating"], d["id"]),
    }
    # In a search, dishes with that name come before other dishes of a restaurant with that name.
    # After that, dishes the user can order come first, then those with the fewest problems.
    found.sort(key=lambda d: (
        bool(f.query) and not _matches_words(d["name"], f.query), len(d["why_not"]),
        *keys[f.sort_by](d),
    ))
    start = (f.page - 1) * f.page_size
    return DishList(
        dishes=[ListedDish(**d) for d in found[start:start + f.page_size]],
        total=len(found), can_order=sum(d["can_order"] for d in found),
        pages=-(-len(found) // f.page_size),
    )
