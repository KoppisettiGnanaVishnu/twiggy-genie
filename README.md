# Twiggy Genie

Order food from any AI assistant, over MCP.

**Status: in progress.** The Commerce API, the MCP server and Genie's agent are done. The website is next.

## The three pieces

1. **Twiggy Commerce API:** restaurants, menus, carts, orders and an order-status simulator.
2. **Twiggy MCP server:** the same features as typed tools for any MCP client.
3. **Genie:** Twiggy's own web chat agent, which uses the same MCP tools.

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
- **When to stop.** One message can use at most 8 AI calls.

## Deploy

The backend runs on Vercel, with `backend` as the project's root folder and `DATABASE_URL`, `GEMINI_API_KEY` and `GROQ_API_KEY` as environment variables. `backend/vercel.json` places it in Singapore, so keep the database there too. Every request makes several database calls, and distance slows each one down.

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

Tests use their own database, `twiggy_test`, on the same Postgres server. It is created automatically.

## AI assistance

This project was built with help from an AI coding assistant (Claude).
