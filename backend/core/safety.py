"""The diet and allergen rule. This is the only place it is written.

Search, menus, the cart and orders all call unsafe_reasons(), so they can never
disagree with each other.
"""

_ALLOWED_VEG_TYPES = {
    "veg": {"veg"},
    "jain": {"veg"},
    "eggetarian": {"veg", "egg"},
    "nonveg": {"veg", "egg", "nonveg"},
}
_VEG_TYPE_NAMES = {"veg": "a vegetarian", "egg": "an egg", "nonveg": "a non-vegetarian"}


def unsafe_reasons(dish: dict, diets: set[str], allergens: set[str]) -> list[str]:
    """Returns why this person must not get this dish. An empty list means it is safe.

    `diets` can hold more than one diet, for example the profile's diet plus one
    asked for in this search. The dish must satisfy all of them.
    """
    reasons = [f"contains {name}" for name in sorted(allergens & set(dish["allergens"]))]
    if any(dish["veg_type"] not in _ALLOWED_VEG_TYPES[diet] for diet in diets):
        reasons.append(f"is {_VEG_TYPE_NAMES[dish['veg_type']]} dish")
    elif "jain" in diets and not dish["jain_friendly"]:
        reasons.append("is not Jain-friendly")
    return reasons
