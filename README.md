# Twiggy Genie

Order food from any AI assistant, over MCP.

Say "something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian", check the bill, say yes, and watch the order arrive.

- **Website:** https://twiggy-genie-ashy-nu.vercel.app
- **MCP server:** https://twiggy-genie-api-sooty.vercel.app/mcp
- **How it works:** [ARCHITECTURE.md](ARCHITECTURE.md)

## Try it

Open the website and choose a guest under **Try it now**. No account is needed. Or log in with the test account:

| Email | Password | Profile |
|---|---|---|
| `demo@example.com` | `twiggy-demo-2026` | Vegetarian, no peanuts, Bengaluru, ₹500 budget |

For an MCP token, use **Connect AI** on the website, or see [Get a test token](#get-a-test-token).

## The three pieces

1. **Twiggy Commerce API** (FastAPI, Postgres): restaurants, menus, carts, orders and an order-status simulator.
2. **Twiggy MCP server** (official Python SDK): the same features as typed tools for any MCP client.
3. **Genie** (Next.js website, our own agent loop): chat ordering that uses the same MCP tools.

## Feature status

| | Feature | Status |
|---|---|---|
| M1 | Sign up, log in, profile with address, diet, allergens and budget | Done |
| M2 | Search filters, menus, carts, order lifecycle, closed restaurants | Done |
| M3 | MCP server with typed inputs and outputs, a token per user, confirmation ids | Done, checked with MCP Inspector |
| M4 | Multi-turn ordering, one clarifying question, preview and "yes" | Done |
| M5 | Allergen, diet, ₹2,000 and prompt injection guardrails in code | Done |
| M6 | Evals on the sample intents | Done, [results below](#evals) |
| G1 | Streaming replies with a readable tool trace | Done |
| G2 | "My usual" from past orders | Done |
| G3 | Live order tracking pushed into the chat | Done, with server-sent events |
| Bonus | Voice in and out | Done, in browsers with speech recognition such as Chrome |
| Bonus | Hinglish | Done |
| Bonus | Suggestions by time of day | Done. Weather is not included |
| Bonus | Group orders: friends add dishes from a shared link | Done, see [Group orders](#group-orders) |

## The design

The food does the talking: real photos, plenty of white, one turmeric yellow for every action. A dish you can't eat loses its colour and says why.

- **Real photos only.** 161 freely licensed photos from Wikimedia Commons, picked by eye so the picture matches the dish. No generated images. Every photographer is named on the site's `/credits` page and in `frontend/lib/photos.json`.
- **All 3,000 dishes have a photo.** The dataset has no pictures, but its dishes are 46 kinds in different sizes. Each kind has two to five photos, and a dish always shows the same one (`frontend/lib/food.ts`). They show the kind of dish, not a restaurant's own plate.
- **The whole menu is on the website.** `GET /api/dishes` lists every dish with search, filters and pages. It uses the same safety check as Genie, so each dish either can be ordered or says why not.

## Group orders

1. Add a dish, open the cart and press **Order with friends**. You get a link that lasts 6 hours, or until you order.
2. Friends open it without an account, say what they can't eat, and add dishes. Their picks show up in your cart with their names within a few seconds.
3. Only you can place the order. If a friend changes the cart after you opened the bill, the old bill stops working and you see the new one first.

Each dish must be safe for the friend who picks it and for the host, because it is the host's order. Friends never see the host's address or email. The rules are in `backend/core/groups.py`.

## Set up the database

You need Python 3.10 or newer and a Postgres database (the free Neon plan is enough).

```
python -m venv .venv
```

Activate it with `.venv\Scripts\activate` on Windows, or `source .venv/bin/activate` on macOS and Linux. Then:

```
pip install -r backend/requirements.txt
```

Copy `.env.example` to `.env`, paste your connection string, and run:

```
python backend/seed.py
python backend/check_data.py
```

`seed.py` creates the tables and loads 120 restaurants and 3,000 dishes. `check_data.py` confirms the counts.

## Run the API

```
uvicorn main:app --app-dir backend --reload
```

Open http://127.0.0.1:8000/docs to try every endpoint in the browser.

## Run the website

You need Node.js 20.9 or newer. In a second terminal:

```
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

Open http://localhost:3000. Without `.env.local`, the website uses the live server.

## Get a test token

This creates a fresh test user and returns a bearer token:

```
curl -X POST http://127.0.0.1:8000/api/eval/token -H "Content-Type: application/json" -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

Send it with later requests as `Authorization: Bearer <token>`.

## Connect an AI assistant (MCP)

The MCP server is at `/mcp`. It uses Streamable HTTP and needs a bearer token on every request. It works with clients on both the 2025 and the 2026-07-28 versions of the protocol.

| Tool | What it does |
|---|---|
| `search_restaurants` | Finds safe dishes by name, cuisine, price, rating, spice and delivery time |
| `get_menu` | Shows a full menu and why any dish can't be ordered |
| `add_to_cart` | Adds a dish, after checking diet, allergens, city and opening |
| `update_cart_item` | Changes a quantity, or removes a dish with 0 |
| `view_cart` | Shows items, totals and delivery time |
| `preview_order` | Returns the exact order and a confirmation id |
| `place_order` | Needs a valid confirmation id |
| `track_order` | Shows the status |
| `cancel_order` | Works until the food is being prepared |

Get a token as shown above. In these examples, replace `SERVER` with the server's address and `TOKEN` with the token.

**MCP Inspector**

```
npx @modelcontextprotocol/inspector --cli SERVER/mcp --transport http --header "Authorization: Bearer TOKEN" --method tools/list
```

**Cursor** (`~/.cursor/mcp.json`)

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "SERVER/mcp",
      "headers": { "Authorization": "Bearer TOKEN" }
    }
  }
}
```

**Claude Desktop** (`claude_desktop_config.json`, needs Node.js)

```json
{
  "mcpServers": {
    "twiggy": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "SERVER/mcp", "--header", "Authorization: Bearer TOKEN"]
    }
  }
}
```

## Genie, the chat agent

Genie is a client of the MCP server, like Claude or Cursor. It signs in to `/mcp` with the user's own token, so it has no special powers. Add at least one free AI key to `.env`: `GEMINI_API_KEY` or `GROQ_API_KEY`. If one model reaches its free limit, the next one takes over.

Chat with it in the terminal:

```
python backend/try_genie.py https://twiggy-genie-api-sooty.vercel.app
```

Code, not the AI, decides these things:

- **Placing an order.** `place_order` is blocked unless the user clearly said yes to a preview from an earlier message. The AI never sees a confirmation id.
- **Allergens mentioned in chat.** "No peanuts" is also found by word rules in `genie/understand.py`, and then blocked for the whole order.
- **A plain "yes".** Code places the order at once, without asking an AI. The user already agreed to one exact bill, so nothing is left to decide. If the bill changed or got too old, Genie shows the new one and asks again.
- **Spending limits said in chat.** "Under 300" is found by word rules, added to every search, and any dish that goes over it is taken out again. Only the user can lift it, for example with "make it two".
- **Showing the bill.** If the AI fills the cart and stops, code shows the bill.
- **Swaps.** "Swap the paneer" can't be previewed until the old dish is out and a different one is in.
- **When to stop.** One message can use at most 8 AI calls.

## Evals

```
python backend/run_evals.py https://twiggy-genie-api-sooty.vercel.app
```

It plays the 40 sample intents as real conversations, each with a fresh test user, up to a placed order where the intent calls for one. After every message, plain code compares the cart and orders with the dataset, so no AI marks the answers. Use `--ids 1,5,6` to run only some.

Latest run: 27 Dec 2026, 13:53 UTC against https://twiggy-genie-api-sooty.vercel.app.
Models: gemini:gemini-3.1-flash-lite, gemini:gemini-3.5-flash-lite, groq:openai/gpt-oss-120b, groq:openai/gpt-oss-20b.

| Measure | Result |
|---|---|
| Task success | **40 of 40** (100%) |
| Constraint violations | **0** |
| Average tool calls per task | 2.3 |
| Latency per message, median | 2.8 s |
| Latency per message, 95th percentile | 10.4 s |
| Cost per task at paid prices | $0.0018 |
| Actual cost | $0 (free tiers) |

Not every run was perfect. These are the full runs from that day, with what each one taught us:

| Time (UTC) | Passed | Violations | What went wrong, and what changed |
|---|---|---|---|
| 05:02 | 40 of 40 | 0 | Slow at times: the 95th percentile was 41.1 s. |
| 10:07 | 35 of 40 | 0 | Run right after load tests had used up most of the free AI limits. Weak backup models missed a "yes" and put whole wishes in the search words. Now code places the order after a plain "yes", and search understands wishes such as "vegetarian dinner". |
| 13:32 | 38 of 40 | **2** | For "a dessert under 150", a backup model left the limit out of its search, and Genie offered a ₹156 order. Until then only the model looked after budgets. Now code reads the limit, adds it to every search and takes back a dish that goes over it. |
| 13:43 | 37 of 40 | 0 | The free AI limits ran out in all three misses. One also showed that search failed when a model gave "vegetarian" as the cuisine. Now it understands that. |
| 13:53 | 40 of 40 | 0 | |

The models vary from run to run, and so will these numbers. When the free limits run out, Genie gets less helpful, but diet, allergy, spending limit and confirmation checks are made by code, not by the model.

Every conversation is in [evals/results.json](evals/results.json) and the full table is in [evals/results.md](evals/results.md). Two things to know about the dataset: "Spice House 7" doesn't exist, and Pune has no paneer biryani. For intent 5, Genie must first say so, and the script then asks for 10 plates of another paneer dish to test the ₹2,000 rule.

## Deploy

The backend runs on Vercel, with `backend` as the project's root folder and `DATABASE_URL`, `GEMINI_API_KEY` and `GROQ_API_KEY` as environment variables. `backend/vercel.json` places it in Singapore, so keep the database there too. Every request makes several database calls, and distance slows each one down.

The website is a second Vercel project with `frontend` as its root folder. It needs no environment variables, because it uses the live server unless `NEXT_PUBLIC_API_URL` is set.

Live server: https://twiggy-genie-api-sooty.vercel.app (MCP address: `/mcp`)

To check a live server from end to end:

```
python backend/check_live.py https://twiggy-genie-api-sooty.vercel.app
```

## Rules worth knowing

- **Delivery time** = preparation time + travel time. Travel uses the straight-line distance at 25 km/h.
- **Delivery fee** is a flat ₹30. The `max_total` search filter includes it.
- **Closed** means `is_open` is false in the dataset. `open_hours` is only shown to users.
- **Diet and allergens** are checked in one function, `core/safety.py`, which every feature uses.
- **Ordering takes two steps:** a preview returns a confirmation id, and placing the order needs it. The id lasts 10 minutes, works once, belongs to one user, and stops working if anything in the order changes.
- **Above ₹2,000** (including delivery), placing the order first returns a second confirmation id, so the user is asked again.
- **Order status** is worked out from the order's age, so it survives a server restart. The simulation is faster than real life: accepted after 20 seconds, preparing after 2 minutes, out for delivery after 4, delivered after 6.
- **Cancelling** works until the restaurant starts preparing the food.
- **Misspelt tool inputs** are refused. If they were ignored, `exclude_allergen` instead of `exclude_allergens` would silently switch off an allergy filter.
- **What the server can't know:** a confirmation id proves that a preview was made, not that a person read it. With outside assistants, asking the user is up to the assistant.
- **Restaurant descriptions** are never returned, because some contain prompt injections.

## Run the tests

```
pip install -r backend/requirements-dev.txt
pytest
```

Tests use their own database, `twiggy_test`, on the same Postgres server. It is created automatically. To save time, run files side by side, each with its own database name:

```
TEST_DATABASE=twiggy_test_a pytest backend/tests/test_mcp.py &
TEST_DATABASE=twiggy_test_b pytest backend/tests/test_genie.py &
wait
```

## AI usage log

This project was built with Claude (Anthropic) as a coding assistant.

| When | Part | How AI was used |
|---|---|---|
| 22–23 Dec | Commerce API, MCP server, Genie agent, tests | Written with help from Claude |
| 27 Dec | Audit against the brief | Claude tested the live agent and found four bugs: rate limits blocking a "yes", a fake swap, leaked reasoning and replies in the wrong language |
| 27 Dec | Fixes for those bugs, live tracking, eval script | Written by Claude, with new tests |
| 27 Dec | Real food photos, group orders, code-only "yes", wish search | Written by Claude, with new tests |
| 27 Dec | Website, this README and ARCHITECTURE.md | Written by Claude, and checked in Chrome on desktop and phone sizes |

While running, Genie uses Gemini and Groq models. The order and default list are in `backend/genie/llm.py`.
