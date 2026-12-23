"""Checks a running Twiggy server through MCP, the way an AI assistant would use it.

Run from the project root:  python backend/check_live.py https://your-server.vercel.app
It makes a test user, places one pretend order, cancels it, and times every step.
"""

import sys
import time

import anyio
import httpx2
from mcp.client.client import Client
from mcp.client.streamable_http import streamable_http_client

PROFILE = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}


async def check(server: str) -> int:
    failures = 0
    async with httpx2.AsyncClient(timeout=60) as http:

        def report(label: str, passed: bool, started: float, detail: str = "") -> None:
            nonlocal failures
            failures += not passed
            seconds = time.perf_counter() - started
            print(f"{'PASS' if passed else 'FAIL'}  {seconds:5.2f}s  {label}  {detail}")

        started = time.perf_counter()
        health = await http.get(f"{server}/api/health")
        report("server and database are awake", health.status_code == 200, started)

        started = time.perf_counter()
        no_token = await http.post(f"{server}/mcp", json={})
        report("no token is refused", no_token.status_code == 401, started)

        started = time.perf_counter()
        made = await http.post(f"{server}/api/eval/token", json=PROFILE)
        report("test token is created", made.status_code == 200, started)
        http.headers["Authorization"] = f"Bearer {made.json()['token']}"

        async with Client(streamable_http_client(f"{server}/mcp", http_client=http)) as mcp:

            async def call(tool: str, **inputs) -> tuple[bool, dict, str, float]:
                started = time.perf_counter()
                result = await mcp.call_tool(tool, inputs)
                text = result.content[0].text if result.is_error else ""
                return not result.is_error, result.structured_content or {}, text, started

            started = time.perf_counter()
            tools = (await mcp.list_tools()).tools
            report("tools are listed", len(tools) == 9, started, f"{len(tools)} tools")

            ok, found, _, started = await call("search_restaurants", min_spice=3, max_total=300)
            dishes = [d for r in found.get("restaurants", []) for d in r["dishes"]]
            safe = all(d["veg_type"] == "veg" and "peanut" not in d["allergens"] for d in dishes)
            report("search finds only safe dishes", ok and bool(dishes) and safe, started)

            ok, _, text, started = await call("place_order", confirmation_id="yes")
            report("a made-up confirmation is refused", "CONFIRMATION_INVALID" in text, started)

            ok, cart, _, started = await call("add_to_cart", dish_id=dishes[0]["id"])
            report("dish is added", ok, started, f"total ₹{cart.get('total')}")

            ok, preview, _, started = await call("preview_order")
            report("order is previewed", ok, started)

            ok, placed, _, started = await call(
                "place_order", confirmation_id=preview.get("confirmation_id", "")
            )
            report("order is placed", ok and placed["placed"], started)

            ok, order, _, started = await call("track_order")
            report("order is tracked", ok, started, order.get("status", ""))

            ok, order, _, started = await call("cancel_order", order_id=order.get("id", ""))
            report("order is cancelled", ok and order["status"] == "CANCELLED", started)

    print("\nEverything works." if not failures else f"\n{failures} checks failed.")
    return 1 if failures else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python backend/check_live.py https://your-server.vercel.app")
    sys.exit(anyio.run(check, sys.argv[1].rstrip("/")))
