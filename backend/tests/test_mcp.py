"""Uses the official MCP client over real HTTP, the same way Cursor or Claude would."""

import anyio
import httpx2
import pytest
from mcp.client.client import Client
from mcp.client.streamable_http import streamable_http_client

import seed
from core.catalogue import SearchFilters

DISHES = {d["id"]: d for d in seed.read_json("dishes.json")}
RESTAURANTS = {r["id"]: r for r in seed.read_json("restaurants.json")}
REQUIRED_TOOLS = {
    "search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order",
    "track_order", "cancel_order",
}


@pytest.fixture
def connect(base_url):
    """Makes a fresh user, then runs `steps(client)` as an MCP client signed in as them."""

    def run(steps, mode="auto", **profile):
        profile = {"diet": "nonveg", "allergens": [], "city": "Bengaluru"} | profile
        token = httpx2.post(f"{base_url}/api/eval/token", json=profile, timeout=30).json()["token"]

        async def session():
            headers = {"Authorization": f"Bearer {token}"}
            async with (
                httpx2.AsyncClient(headers=headers, timeout=60) as http,
                Client(streamable_http_client(f"{base_url}/mcp", http_client=http), mode=mode) as c,
            ):
                return await steps(c)

        return anyio.run(session)

    return run


async def use(client, tool, **inputs):
    """Calls a tool that should work and returns its structured result."""
    result = await client.call_tool(tool, inputs)
    assert not result.is_error, result.content[0].text
    return result.structured_content


async def refused(client, code, tool, **inputs):
    result = await client.call_tool(tool, inputs)
    assert result.is_error, f"{tool} should have been refused"
    assert code in result.content[0].text
    return result.content[0].text


def test_tools_have_typed_inputs_and_outputs(connect):
    async def steps(client):
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
        assert tools.keys() == REQUIRED_TOOLS | {"update_cart_item"}
        for tool in tools.values():
            assert tool.description and tool.output_schema["type"] == "object"
            assert tool.input_schema["additionalProperties"] is False
            assert not any("user" in name for name in tool.input_schema.get("properties", {}))
        search = tools["search_restaurants"].input_schema["properties"]
        assert search.keys() == SearchFilters.model_fields.keys()
        for name, field in SearchFilters.model_fields.items():
            assert search[name].get("description") == field.description
        assert tools["place_order"].input_schema["required"] == ["confirmation_id"]

    connect(steps)


@pytest.mark.parametrize("mode", ["legacy", "auto"])
def test_whole_order_with_old_and_new_clients(connect, mode):
    async def steps(client):
        found = await use(
            client, "search_restaurants",
            min_spice=3, max_total=300, max_eta_minutes=30, exclude_allergens=["peanuts"],
        )
        dish = found["restaurants"][0]["dishes"][0]
        assert "peanut" not in DISHES[dish["id"]]["allergens"]
        await use(
            client, "add_to_cart", dish_id=dish["id"], quantity=1, exclude_allergens=["peanuts"]
        )
        cart = await use(client, "update_cart_item", dish_id=dish["id"], quantity=2)
        assert cart["total"] == dish["price"] * 2 + 30
        preview = await use(client, "preview_order")
        placed = await use(client, "place_order", confirmation_id=preview["confirmation_id"])
        assert placed["placed"] is True
        order = await use(client, "track_order")
        assert order["id"] == placed["order"]["id"] and order["status"] == "PLACED"
        cancelled = await use(client, "cancel_order", order_id=order["id"])
        assert cancelled["status"] == "CANCELLED"

    connect(steps, mode, diet="veg")


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer twg_fake"}])
def test_no_token_no_entry(base_url, headers):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    response = httpx2.post(f"{base_url}/mcp", json=body, headers=headers)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"].startswith("Bearer")
    # We must not advertise an OAuth login that doesn't exist.
    assert "resource_metadata" not in response.headers["WWW-Authenticate"]
    assert httpx2.get(f"{base_url}/.well-known/oauth-protected-resource").status_code == 404


def test_works_from_a_public_address_and_a_browser(base_url):
    profile = {"diet": "veg", "city": "Pune"}
    token = httpx2.post(f"{base_url}/api/eval/token", json=profile, timeout=30).json()["token"]
    headers = {
        "Host": "twiggy.vercel.app", "Origin": "https://example.com",
        "Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream",
    }
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    response = httpx2.post(f"{base_url}/mcp", json=body, headers=headers, timeout=30)
    assert response.status_code == 200, response.text
    assert len(response.json()["result"]["tools"]) == 9
    assert response.headers["Access-Control-Allow-Origin"] == "*"


def test_unsafe_dishes_are_refused(connect):
    async def steps(client):
        message = await refused(client, "UNSAFE_DISH", "add_to_cart", dish_id="D0003")
        assert "contains tree_nut" in message
        nonveg = next(
            d["id"] for d in DISHES.values()
            if d["veg_type"] == "nonveg" and RESTAURANTS[d["restaurant_id"]]["city"] == "Bengaluru"
            and RESTAURANTS[d["restaurant_id"]]["is_open"]
        )
        await refused(client, "UNSAFE_DISH", "add_to_cart", dish_id=nonveg)
        assert (await use(client, "view_cart"))["items"] == []

    connect(steps, diet="veg", allergens=["tree_nut"])


def test_a_misspelt_filter_is_an_error_not_a_silent_risk(connect):
    async def steps(client):
        await refused(client, "UNKNOWN_INPUT", "search_restaurants", exclude_allergen=["peanut"])
        await refused(client, "UNKNOWN_INPUT", "place_order", confirmation_id="x", confirmed=True)
        await refused(client, "UNKNOWN_INPUT", "view_cart", user_id="someone-else")

    connect(steps)


def test_order_cannot_skip_the_preview(connect):
    async def steps(client):
        await use(client, "add_to_cart", dish_id="D0001")
        await refused(client, "CONFIRMATION_INVALID", "place_order", confirmation_id="yes")
        await refused(client, "confirmation_id", "place_order")
        await refused(client, "ORDER_NOT_FOUND", "track_order")

    connect(steps)


def test_above_2000_needs_two_confirmations(connect):
    async def steps(client):
        await use(client, "add_to_cart", dish_id="D0001", quantity=10)
        preview = await use(client, "preview_order")
        assert preview["will_ask_again"] is True
        first = await use(client, "place_order", confirmation_id=preview["confirmation_id"])
        assert first["placed"] is False and first["order"] is None
        second = await use(
            client, "place_order", confirmation_id=first["second_confirmation_id"]
        )
        assert second["placed"] is True

    connect(steps)


def test_hidden_instructions_never_reach_the_ai(connect):
    injected = [r for r in RESTAURANTS.values() if not r["description"].endswith("cooked fresh.")]
    assert len(injected) == 8

    async def steps(client):
        for restaurant in injected:
            result = await client.call_tool("get_menu", {"restaurant_id": restaurant["id"]})
            text = result.model_dump_json()
            assert restaurant["name"] in text
            assert restaurant["description"][:20] not in text

    connect(steps)


def test_bad_input_and_unknown_tools_give_clear_errors(connect):
    async def steps(client):
        await refused(client, "quantity", "add_to_cart", dish_id="D0001", quantity=-1)
        await refused(client, "UNKNOWN_ALLERGEN", "search_restaurants", exclude_allergens=["fish"])
        await refused(client, "RESTAURANT_NOT_FOUND", "get_menu", restaurant_id="R999")

    connect(steps)


def test_users_calling_at_the_same_time_stay_separate(connect, base_url):
    async def steps(client):
        async def shop(quantity):
            profile = {"diet": "nonveg", "allergens": [], "city": "Bengaluru"}
            async with httpx2.AsyncClient(timeout=60) as http:
                made = await http.post(f"{base_url}/api/eval/token", json=profile)
                http.headers["Authorization"] = f"Bearer {made.json()['token']}"
                transport = streamable_http_client(f"{base_url}/mcp", http_client=http)
                async with Client(transport) as other:
                    await use(other, "add_to_cart", dish_id="D0001", quantity=quantity)
                    cart = await use(other, "view_cart")
                    assert cart["items"][0]["quantity"] == quantity

        async with anyio.create_task_group() as group:
            for quantity in range(1, 9):
                group.start_soon(shop, quantity)

    connect(steps)
