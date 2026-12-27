"""Things that are too important to leave to an AI model.

1. Did the user really say yes?
2. Did the user mention an allergen?
3. Did the user ask to swap a dish?
4. Which language should the reply be in?

All are simple word rules, so they give the same answer every time and can be tested.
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


_POLITE = {
    "please", "pls", "thanks", "thank", "you", "it", "the", "order", "place", "go", "ahead", "do",
    "looks", "good", "kar", "karo", "theek", "thik", "hai", "kardo", "that's", "fine", "genie",
}


def is_only_yes(message: str) -> bool:
    """A yes with nothing else in it. "Yes, and add a coke" is not one."""
    words = set(re.findall(r"[\w']+|👍", message.lower().replace("’", "'")))
    return is_yes(message) and words <= _YES | _POLITE


def wants_swap(message: str) -> bool:
    return bool(re.search(r"\b(swap|replace|exchange|badal|badlo)\b", message.lower()))


_HINGLISH = {
    "hai", "hain", "ka", "ki", "ke", "ko", "kya", "kuch", "mujhe", "chahiye", "khana", "bhai",
    "yaar", "karo", "kar", "do", "nahi", "nahin", "haan", "mangwao", "mangao", "andar", "wala",
    "aur", "se", "mein", "bhej", "acha", "accha", "theek", "thik", "mat", "bina", "jaldi",
}


def language_of(messages: list[str]) -> str:
    """The language of the newest message that shows one. "Ok" alone says nothing."""
    for message in reversed(messages):
        if re.search(r"[\u0900-\u0d7f]", message):
            return "the same Indian script the user wrote in"
        words = re.findall(r"[a-z]+", message.lower())
        if len(set(words) & _HINGLISH) >= 2:
            return "Hinglish (Hindi in English letters)"
        if len(words) >= 3:
            return "English"
    return "English"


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
