"""Two things that are too important to leave to an AI model.

1. Did the user really say yes?
2. Did the user mention an allergen?

Both are simple word rules, so they give the same answer every time and can be tested.
"""

import re

from core.diet import allergens_named

_YES = {
    "yes", "yeah", "yep", "yup", "ok", "okay", "sure", "confirm", "confirmed", "proceed",
    "haan", "haa", "ha", "ji", "avunu", "sare", "👍",
}
_YES_PHRASES = (
    "go ahead", "place it", "place the order", "order it", "do it", "looks good",
    "theek hai", "thik hai", "kar do", "kardo",
)
_NOT_YES = {
    "no", "nope", "not", "don't", "dont", "wait", "stop", "cancel", "never", "but", "instead",
    "change", "nahi", "nahin", "mat", "ruko", "vaddu",
}


def is_yes(message: str) -> bool:
    """True only for a clear yes. When in doubt it says no, and Genie asks again."""
    text = message.lower().replace("’", "'")
    words = set(re.findall(r"[\w']+|👍", text))
    if "?" in text or words & _NOT_YES:
        return False
    return bool(words & _YES) or any(phrase in text for phrase in _YES_PHRASES)


_BEFORE = re.compile(  # "no peanuts", "allergic to soy and dairy", but not "no, peanuts are fine"
    r"(?<!not )\b(?:no|without|avoid|skip|exclude|allergic to|allergy to|allergies to|"
    r"can't have|cannot have|can't eat|cannot eat|don't eat)\b(?!\s*,)([^.?!;]*)"
)
_AFTER = re.compile(  # "peanut-free", "nut allergy", "anda nahi"
    r"\b((?:tree )?\w+)[- ](?:free|allergy|allergies|intolerant|intolerance|nahi|nahin|ke bina)\b"
)
_JOINERS = {"and", "or", "any", "nor", "also", "the", "to"}


def mentioned_allergens(message: str) -> list[str]:
    """Finds allergens the user wants to avoid. It can only make an order stricter."""
    text = message.lower().replace("’", "'")
    found: set[str] = set()
    for match in _BEFORE.finditer(text):
        words = re.findall(r"[a-z]+", match.group(1).replace("tree nut", "treenut"))
        for word in words:
            names = allergens_named(word)
            if not names and word not in _JOINERS:
                break  # the list of allergens has ended
            found.update(names)
    for match in _AFTER.finditer(text):
        phrase = match.group(1)
        found.update(allergens_named(phrase) or allergens_named(phrase.split()[-1]))
    return sorted(found)
