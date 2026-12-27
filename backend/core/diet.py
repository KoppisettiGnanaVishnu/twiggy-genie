"""Turns the many ways people write diets and allergens into one fixed spelling.

An unknown word is always an error. Quietly ignoring an allergen we don't
understand could put unsafe food in front of the user.
"""

from .errors import TwiggyError

DIETS = ("veg", "jain", "eggetarian", "nonveg")
ALLERGENS = ("dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut")

_DIET_WORDS = {
    "vegetarian": "veg",
    "pureveg": "veg",
    "eggitarian": "eggetarian",
    "nonvegetarian": "nonveg",
}

# One word can mean more than one allergen: "nuts" blocks peanuts and tree nuts.
_ALLERGEN_WORDS = {
    "dairy": ["dairy", "milk", "lactose", "doodh"],
    "egg": ["egg", "eggs", "anda"],
    "gluten": ["gluten", "wheat"],
    "peanut": ["peanut", "peanuts", "groundnut", "groundnuts", "mungfali", "nut", "nuts"],
    "shellfish": ["shellfish", "prawn", "prawns", "shrimp", "crab"],
    "soy": ["soy", "soya", "soybean", "soybeans"],
    "tree_nut": [
        "treenut", "treenuts", "nut", "nuts", "cashew", "cashews",
        "almond", "almonds", "pistachio", "pistachios", "walnut", "walnuts",
    ],
}


def _squash(word: str) -> str:
    """'Tree-Nuts ' and 'tree_nuts' both become 'treenuts'."""
    return "".join(ch for ch in word.lower() if ch.isalnum())


def normalise_diet(value: str) -> str:
    word = _squash(value)
    diet = _DIET_WORDS.get(word, word)
    if diet not in DIETS:
        raise TwiggyError("UNKNOWN_DIET", f"Diet must be one of: {', '.join(DIETS)}.", 422)
    return diet


def diet_named(word: str) -> str | None:
    """'vegetarian' gives 'veg'. A word that isn't a diet gives None."""
    word = _squash(word)
    diet = _DIET_WORDS.get(word, word)
    return diet if diet in DIETS else None


def allergens_named(word: str) -> list[str]:
    """'groundnuts' gives ['peanut']. A word that isn't an allergen gives []."""
    word = _squash(word)
    return [name for name, words in _ALLERGEN_WORDS.items() if word in words]


def normalise_allergens(values: list[str]) -> list[str]:
    found: set[str] = set()
    for value in values:
        matches = allergens_named(value)
        if not matches:
            raise TwiggyError(
                "UNKNOWN_ALLERGEN",
                f"We can't check dishes for '{value[:40]}'. "
                f"Our menus only list: {', '.join(ALLERGENS)}.",
                422,
            )
        found.update(matches)
    return sorted(found)
