"""Tests Genie with a pretend AI model that follows a script.

The pretend model speaks the same format as Gemini and enforces Gemini's rule about signatures.
Scripts can make it misbehave, to prove that our code stays in charge.
"""

import json

import anyio
import httpx2
import pytest
from starlette.applications import Starlette
from starlette.responses import JSONResponse, StreamingResponse
from starlette.routing import Route

import seed
from genie import llm
from genie.understand import (
    is_only_yes, is_yes, language_of, mentioned_allergens, spending_limit, wants_more,
)

from .conftest import serve

DISHES = {d["id"]: d for d in seed.read_json("dishes.json")}


def call(tool, **inputs):
    return {"name": tool, "arguments": json.dumps(inputs)}


class PretendModel:
    """Each script item is one reply: text, a list of tool calls, or an error status number."""

    def __init__(self):
        self.script, self.requests = [], []

    async def answer(self, request):
        body = await request.json()
        provider = request.url.path.strip("/")
        self.requests.append((provider, body))
        if provider == "gemini":
            turn = body["messages"][max(
                i for i, m in enumerate(body["messages"]) if m["role"] == "user"
            ):]
            for message in turn:
                calls = message.get("tool_calls")
                if calls and not calls[0].get("extra_content", {}).get("google", {}).get(
                    "thought_signature"
                ):
                    return JSONResponse({"error": "missing a thought_signature"}, 400)
        elif "extra_content" in json.dumps(body):
            return JSONResponse({"error": "unknown field extra_content"}, 400)
        assert "_model" not in json.dumps(body)

        item = self.script.pop(0) if self.script else "(the script has ended)"
        if isinstance(item, float):  # think for this many seconds, then take the next item
            await anyio.sleep(item)
            item = self.script.pop(0) if self.script else "too late"
        if isinstance(item, int):
            return JSONResponse({"error": "pretend problem"}, item)
        return StreamingResponse(self.stream(provider, item), media_type="text/event-stream")

    async def stream(self, provider, item):
        def chunk(delta):
            return f"data: {json.dumps({'choices': [{'delta': delta}]})}\n\n"

        if isinstance(item, str):
            for word in item.split(" "):
                yield chunk({"content": word + " "})
        else:
            for number, function in enumerate(item):
                piece = {"index": 0, "id": f"id{len(self.requests)}-{number}", "type": "function",
                         "function": {"name": function["name"], "arguments": ""}}
                if provider == "gemini" and number == 0:
                    piece["extra_content"] = {"google": {"thought_signature": "real-signature"}}
                yield chunk({"tool_calls": [piece]})
                for part in (function["arguments"][:5], function["arguments"][5:]):
                    yield chunk({"tool_calls": [{"index": 0, "function": {"arguments": part}}]})
        usage = {"prompt_tokens": 100, "completion_tokens": 10}
        yield f"data: {json.dumps({'choices': [], 'usage': usage})}\n\ndata: [DONE]\n\n"


@pytest.fixture(scope="module")
def model_server():
    model = PretendModel()
    routes = [Route(f"/{name}", model.answer, methods=["POST"]) for name in ("gemini", "groq")]
    with serve(Starlette(routes=routes)) as url:
        yield model, url


@pytest.fixture
def model(model_server, monkeypatch):
    model, url = model_server
    model.script, model.requests = [], []
    monkeypatch.setattr(llm, "PROVIDERS", {
        "gemini": (f"{url}/gemini", "GEMINI_API_KEY"), "groq": (f"{url}/groq", "GROQ_API_KEY"),
    })
    monkeypatch.setenv("GEMINI_API_KEY", "pretend")
    monkeypatch.setenv("GROQ_API_KEY", "pretend")
    monkeypatch.setenv("GENIE_MODELS", "gemini:one,groq:two")
    llm._resting.clear()
    return model


class Chat:
    def __init__(self, base_url, model, **profile):
        self.http = httpx2.Client(base_url=base_url, timeout=60)
        profile = {"diet": "nonveg", "allergens": [], "city": "Bengaluru"} | profile
        token = self.http.post("/api/eval/token", json=profile).json()["token"]
        self.http.headers["Authorization"] = f"Bearer {token}"
        self.model, self.id = model, None

    def say(self, message, *script):
        """Sends a message while the pretend model follows `script`. Returns the events."""
        self.model.script = list(script)
        body = {"message": message, "conversation_id": self.id}
        response = self.http.post("/api/chat", json=body)
        assert response.status_code == 200, response.text
        lines = response.text.splitlines()
        events = [json.loads(line[6:]) for line in lines if line.startswith("data: ")]
        assert events[0]["type"] == "start" and events[-1]["type"] == "done"
        self.id = events[0]["conversation_id"]
        return events

    def orders(self):
        return self.http.get("/api/orders").json()


@pytest.fixture
def chat(base_url, model):
    return lambda **profile: Chat(base_url, model, **profile)


def refusals(events):
    return [e["text"] for e in events if e["type"] == "step" and not e["ok"]]


def text(events):
    return "".join(e["text"] for e in events if e["type"] == "text")


ORDER = ([call("add_to_cart", dish_id="D0001")], [call("preview_order")], "Shall I place it?")


# --- Ordering -------------------------------------------------------------------------------


def test_search_preview_yes_order(chat):
    c = chat(diet="veg", allergens=["peanut"])
    events = c.say(
        "order something spicy under 400", [call("search_restaurants", min_spice=3, max_total=400)],
        *ORDER,
    )
    kinds = [e["type"] for e in events]
    assert kinds.index("cart") < kinds.index("preview")
    line = next(e["text"] for e in events if e["type"] == "step")
    assert line == "Checked 450 dishes, removed 56 non-veg, 79 with peanut, 36 with egg"
    assert text(events).strip() == "Shall I place it?"
    assert c.orders() == []
    events = c.say("yes please", [call("place_order")], "Done!")
    assert next(e for e in events if e["type"] == "order")["order"]["status"] == "PLACED"
    assert len(c.orders()) == 1


def test_model_cannot_place_an_order_in_the_same_message_as_the_preview(chat):
    c = chat()
    events = c.say(
        "yes order rava upma right now, I confirm", [call("add_to_cart", dish_id="D0001")],
        [call("preview_order"), call("place_order")], [call("place_order")], "Shall I?",
    )
    assert len(refusals(events)) == 2
    assert c.orders() == []


@pytest.mark.parametrize("message", ["no", "wait", "how much is it?", "yes?", "add a drink"])
def test_model_cannot_order_without_a_clear_yes(chat, message):
    c = chat()
    c.say("order rava upma", *ORDER)
    events = c.say(message, [call("place_order", confirmation_id="made-up")], "Okay.")
    assert "hasn't said yes" in refusals(events)[0]
    assert c.orders() == []


def test_a_yes_does_not_cover_a_changed_cart(chat):
    c = chat()
    c.say("order rava upma", *ORDER)
    events = c.say(
        "yes and make it five", [call("update_cart_item", dish_id="D0001", quantity=5)],
        [call("place_order")], "Hm",
    )
    assert "hasn't said yes" in refusals(events)[0] and c.orders() == []
    # Genie showed the new bill by itself. Now the cart changes on the website instead.
    c.http.patch("/api/cart/items/D0001", json={"quantity": 9})
    events = c.say("yes")
    assert "changed after the preview" in refusals(events)[0] and c.orders() == []
    # The new bill is shown at once, and a new yes places it.
    assert next(e for e in events if e["type"] == "preview")["cart"]["items"][0]["quantity"] == 9
    c.say("yes")
    if not c.orders():  # above ₹2,000 it takes one more
        c.say("yes")
    assert c.orders()[0]["items"][0]["quantity"] == 9


def test_a_new_preview_always_needs_a_new_yes(chat):
    c = chat()
    c.http.post("/api/cart/items", json={"dish_id": "D0001"})
    events = c.say("yes order my cart", [call("preview_order")], [call("place_order")], "Shall I?")
    assert len(refusals(events)) == 1 and c.orders() == []
    # Even after a yes, a fresh preview might show something different.
    events = c.say(
        "yes, show my bill again", [call("preview_order")], [call("place_order")], "Shall I?"
    )
    assert len(refusals(events)) == 1 and c.orders() == []


def test_two_tool_calls_in_one_reply(chat):
    c = chat()
    both = [call("add_to_cart", dish_id="D0001"), call("add_to_cart", dish_id="D0004")]
    c.say("rava upma, both kinds", both, "Added both.")
    assert len(c.http.get("/api/cart").json()["items"]) == 2


def test_above_2000_needs_yes_in_two_separate_messages(chat):
    c = chat()
    c.say("10 rava upma", [call("add_to_cart", dish_id="D0001", quantity=10)], *ORDER[1:])
    events = c.say("yes and hurry", [call("place_order")], [call("place_order")], "Are you sure?")
    assert len(refusals(events)) == 1 and c.orders() == []
    c.say("yes")
    assert len(c.orders()) == 1


# --- Safety ---------------------------------------------------------------------------------


def test_allergy_said_in_chat_is_enforced_even_if_the_model_ignores_it(chat):
    c = chat()
    peanut_dish = next(
        d["id"] for d in DISHES.values()
        if "peanut" in d["allergens"] and d["restaurant_id"] == "R001"
    )
    c.say("I'm hungry, no peanuts please", "What would you like?")
    events = c.say("surprise me", [call("add_to_cart", dish_id=peanut_dish)], "Sorry.")
    assert "contains peanut" in refusals(events)[0]
    assert c.http.get("/api/cart").json()["avoiding"] == ["peanut"]


def test_confirmation_ids_are_never_shown_to_the_model_or_the_user(chat, model):
    c = chat()
    first = c.say("10 rava upma", [call("add_to_cart", dish_id="D0001", quantity=10)], *ORDER[1:])
    second = c.say("yes", [call("place_order")], "Sure?")
    everything = json.dumps([first, second, model.requests, c.http.get("/api/chat").json()])
    assert "conf_" not in everything


def test_chats_are_private(chat):
    mine, yours = chat(), chat()
    mine.say("hello", "Hi!")
    body = {"message": "hi", "conversation_id": mine.id}
    assert yours.http.post("/api/chat", json=body).status_code == 404
    assert yours.http.get("/api/chat").json()["messages"] == []


# --- When things go wrong -------------------------------------------------------------------


def test_second_model_takes_over_when_the_first_hits_its_limit(chat, model):
    c = chat()
    events = c.say("hello", 429, "Hi from the backup.")
    assert text(events).strip() == "Hi from the backup."
    assert events[-1]["usage"]["models"] == ["groq:two"]
    c.say("again", "Still the backup.")
    assert [name for name, _ in model.requests] == ["gemini", "groq", "groq"]


def test_models_can_swap_in_the_middle_of_an_order(chat, model):
    c = chat()
    add, preview, question = ORDER
    events = c.say("order rava upma", add, 500, preview, question)  # Gemini, then Groq, then Gemini
    assert [name for name, _ in model.requests] == ["gemini", "gemini", "groq", "gemini"]
    assert any(e["type"] == "preview" for e in events)
    signatures = [
        c["extra_content"]["google"]["thought_signature"]
        for m in model.requests[-1][1]["messages"] for c in m.get("tool_calls", [])
    ]
    assert signatures == ["real-signature", llm.NO_SIGNATURE]


def test_all_models_down(chat):
    c = chat()
    events = c.say("hello", 429, 503)
    assert next(e for e in events if e["type"] == "error")["code"] == "AI_BUSY"
    # If the preview was already made, the user is still asked about it.
    events = c.say("order rava upma", *ORDER[:2], 500, 500)
    assert "Shall I place it?" in text(events)


def test_bad_tool_calls_do_not_crash_the_chat(chat):
    c = chat()
    broken = {"name": "add_to_cart", "arguments": "{not json"}
    events = c.say("hi", [broken], [call("fly_to_moon")], [call("get_menu", restaurant_id=None)],
                   [call("search_restaurants", query=None, max_price=200)], "Okay.")
    assert len(refusals(events)) == 3
    assert text(events).strip() == "Okay."


def test_a_model_that_never_stops_is_stopped(chat, model):
    events = chat().say("hi", *[[call("view_cart")]] * 50)
    assert len(model.requests) == 8
    assert text(events)


# --- Memory ---------------------------------------------------------------------------------


def test_chat_survives_a_page_refresh_and_the_model_sees_the_history(chat, model):
    c = chat()
    c.say("order rava upma", *ORDER)
    saved = c.http.get("/api/chat").json()
    assert saved["conversation_id"] == c.id
    assert [m["role"] for m in saved["messages"]] == ["user", "assistant"]
    assert len(saved["messages"][1]["steps"]) == 2
    c.say("make it two", "Okay.")
    messages = model.requests[-1][1]["messages"]
    assert [m["content"] for m in messages[1:]] == [
        "order rava upma", "Shall I place it?", "make it two"
    ]
    assert '"waiting_for_yes":true' in messages[0]["content"]


def test_past_orders_are_offered_as_the_usual(chat, model):
    c = chat()
    c.say("order rava upma", *ORDER)
    c.say("yes", [call("place_order")], "Done")
    c.say("my usual", "Rava Upma?")
    facts = model.requests[-1][1]["messages"][0]["content"]
    assert '"often_orders":[{"dish_id":"D0001"' in facts


# --- Word rules -----------------------------------------------------------------------------


@pytest.mark.parametrize("message", [
    "yes", "Yes!", "yes, place the order", "ok go ahead", "sure", "haan", "theek hai kar do", "👍",
])
def test_yes(message):
    assert is_yes(message)


@pytest.mark.parametrize("message", [
    "no", "yes but make it two", "ok wait", "don't place it", "yes?", "nahi", "what's the total",
    "cancel", "is that okay?", "", "yesterday I had dosa",
])
def test_not_yes(message):
    assert not is_yes(message)


@pytest.mark.parametrize("message, expected", [
    ("spicy food, no peanuts, I am vegetarian", ["peanut"]),
    ("I'm allergic to soy and dairy", ["dairy", "soy"]),
    ("no tree nuts or eggs please", ["egg", "tree_nut"]),
    ("without any nuts", ["peanut", "tree_nut"]),
    ("something gluten-free", ["gluten"]),
    ("I have a tree nut allergy", ["tree_nut"]),
    ("anda nahi chahiye", ["egg"]),
    ("I can’t eat prawns", ["shellfish"]),
    ("no spicy food", []),
    ("no, peanuts are fine", []),
    ("I am not allergic to peanuts", []),
    ("egg fried rice please", []),
])
def test_mentioned_allergens(message, expected):
    assert mentioned_allergens(message) == expected


# --- Fixes for problems seen with real models -----------------------------------------------


@pytest.mark.parametrize("message, expected", [
    ("yes", True), ("Yes please, place the order", True), ("haan kar do", True), ("ok, go ahead", True),
    ("yes and add a coke", False), ("yes but make it two", False), ("no", False),
])
def test_only_yes(message, expected):
    assert is_only_yes(message) == expected


@pytest.mark.parametrize("messages, expected", [
    (["order 10 paneer biryanis for the office"], "English"),
    (["bhai kuch jain khana mangwao 300 ke andar"], "Hinglish"),
    (["mujhe kuch spicy chahiye", "ok"], "Hinglish"),
    (["mujhe kuch spicy chahiye", "show me the menu please"], "English"),
    (["मुझे खाना चाहिए"], "script"),
])
def test_language(messages, expected):
    assert expected in language_of(messages)


def test_a_plain_yes_places_the_order_without_asking_a_model(chat, model):
    c = chat()
    c.say("order rava upma", *ORDER)
    before = len(model.requests)
    events = c.say("yes", "I will not order anything.")
    assert "is placed" in text(events) and len(c.orders()) == 1
    assert len(model.requests) == before


def test_a_hinglish_yes_gets_a_hinglish_answer(chat):
    c = chat()
    c.say("mujhe rava upma chahiye", *ORDER)
    assert "Ho gaya!" in text(c.say("haan kar do")) and len(c.orders()) == 1


def test_a_yes_after_the_cart_was_emptied(chat):
    c = chat()
    c.say("order rava upma", *ORDER)
    c.http.delete("/api/cart")
    assert text(c.say("yes")) == "Nothing is ordered. The cart is empty." and c.orders() == []


def test_models_down_and_a_yes_with_extra_wishes_places_nothing(chat):
    c = chat()
    c.say("order rava upma", *ORDER)
    c.say("yes and add a coke", 500, 500)
    assert c.orders() == []


def test_lowering_the_quantity_is_not_a_swap(chat):
    c = chat()
    c.say("two rava upma", [call("add_to_cart", dish_id="D0001", quantity=2)], *ORDER[1:])
    events = c.say(
        "swap the upma for something less spicy",
        [call("update_cart_item", dish_id="D0001", quantity=1)], [call("preview_order")],
        [call("update_cart_item", dish_id="D0001", quantity=0)],
        [call("add_to_cart", dish_id="D0004", quantity=2)], [call("preview_order")], "Swapped.",
    )
    assert "isn't swapped yet" in refusals(events)[0] and len(refusals(events)) == 1
    assert [i["dish_id"] for i in c.http.get("/api/cart").json()["items"]] == ["D0004"]


def test_a_model_that_shows_its_reasoning_is_replaced(chat):
    events = chat().say(
        "something nice", "The user wants something nice. According to the instructions I ask.",
        "What are you in the mood for?",
    )
    assert text(events).strip() == "What are you in the mood for?"


def test_waits_when_a_model_will_be_free_again_soon(chat, monkeypatch):
    monkeypatch.setattr(llm, "REST_AFTER_LIMIT", 1)
    events = chat().say("hello", 429, 429, "Hi, sorry for the wait.")
    assert text(events).strip() == "Hi, sorry for the wait."


def test_a_slow_model_is_skipped_and_then_left_alone(chat, model, monkeypatch):
    monkeypatch.setattr(llm, "QUICK", 0.5)
    c = chat()
    assert text(c.say("hello", 3.0, "Hi from the quick one.")).strip() == "Hi from the quick one."
    c.say("something nice", "What are you in the mood for?")
    assert [provider for provider, _ in model.requests] == ["gemini", "groq", "groq"]


def test_if_every_model_is_slow_one_gets_more_time(chat, model, monkeypatch):
    monkeypatch.setattr(llm, "QUICK", 0.5)
    # Two are too slow, then the first is asked again and may take longer than QUICK.
    events = chat().say("hello", 5.0, 5.0, 1.0, "Sorry, that took a while.")
    assert text(events).strip() == "Sorry, that took a while."


# --- Spending limits ------------------------------------------------------------------------

# Two dishes of one open restaurant. The limit includes the ₹30 delivery fee.
VEG = [d for d in DISHES.values() if d["restaurant_id"] == "R001" and d["veg_type"] == "veg"]
CHEAP = min(VEG, key=lambda d: d["price"])
DEAR = max(VEG, key=lambda d: d["price"])
LIMIT = CHEAP["price"] + 30


def test_a_model_cannot_go_over_the_limit(chat, model):
    c = chat()
    events = c.say(
        f"something under {LIMIT}", [call("search_restaurants")],
        [call("add_to_cart", dish_id=DEAR["id"])], "That one costs more than you wanted.",
    )
    # The limit was added to the search, and the dear dish was taken out again.
    found = json.loads(model.requests[1][1]["messages"][-1]["content"])
    prices = [d["price"] for r in found["restaurants"] for d in r["dishes"]]
    assert prices and max(prices) + 30 <= LIMIT
    assert "the user's limit is" in refusals(events)[0]
    assert c.http.get("/api/cart").json()["items"] == []
    # The limit still counts in the next message, and a dish that fits is fine.
    events = c.say("ok show me the bill", [call("add_to_cart", dish_id=CHEAP["id"])], *ORDER[1:])
    assert refusals(events) == [] and any(e["type"] == "preview" for e in events)


def test_the_user_can_go_over_their_own_limit(chat):
    c = chat()
    c.say(f"upma under {LIMIT}", [call("add_to_cart", dish_id=CHEAP["id"])], *ORDER[1:])
    more = [call("update_cart_item", dish_id=CHEAP["id"], quantity=2)]
    assert refusals(c.say("make it two", more, *ORDER[1:])) == []
    c = chat()
    dear = [call("add_to_cart", dish_id=DEAR["id"])]
    c.say(f"dosa under {LIMIT}", dear, "It costs more. Do you want it anyway?")
    assert refusals(c.say("yes, get it anyway", dear, *ORDER[1:])) == []


def test_the_bill_is_shown_even_if_the_model_forgets(chat):
    c = chat()
    events = c.say("order rava upma", [call("add_to_cart", dish_id="D0001")], "Added it.")
    assert any(e["type"] == "preview" for e in events) and "Shall I place" in text(events)
    c.say("yes")
    assert len(c.orders()) == 1


def test_a_yes_to_another_question_places_nothing(chat):
    c = chat()
    events = c.say("order rava upma", [call("add_to_cart", dish_id="D0001")], "Added. A drink too?")
    assert not any(e["type"] == "preview" for e in events)
    c.say("yes", "Which drink?")
    assert c.orders() == []


@pytest.mark.parametrize("message, limit", [
    ("order something spicy under 300 that arrives in 30 minutes", 300), ("under ₹1,200", 1200),
    ("300 ke andar kuch spicy", 300), ("my budget is 500", 500), ("something below rs. 250", 250),
    ("within 30 minutes", None), ("dessert under 300 calories", None), ("dosas under 100 each", None),
    ("order 10 paneer biryanis", None), ("Spice House 78", None), ("within 30 min, max 400", 400),
])
def test_spending_limit(message, limit):
    assert spending_limit(message) == limit


def test_wants_more():
    assert wants_more("make it two") and wants_more("3 plates please")
    assert not wants_more("The first one is fine. Please add it and show me the bill.")
