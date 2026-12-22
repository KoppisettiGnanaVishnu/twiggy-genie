# Twiggy Genie

Order food from any AI assistant, over MCP.

**Status: in progress.** The Commerce API is done: accounts, search, menus, carts and orders.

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

## Rules worth knowing

- **Delivery time** = preparation time + travel time. Travel uses the straight-line distance at 25 km/h.
- **Delivery fee** is a flat ₹30. The `max_total` search filter includes it.
- **Closed** means `is_open` is false in the dataset. `open_hours` is only shown to users.
- **Diet and allergens** are checked in one function, `core/safety.py`, which every feature uses.
- **Ordering takes two steps:** a preview returns a confirmation id, and placing the order needs it. The id lasts 10 minutes, works once, belongs to one user, and stops working if anything in the order changes.
- **Above ₹2,000** (including delivery), placing the order first returns a second confirmation id, so the user is asked again.
- **Order status** is worked out from the order's age, so it survives a server restart. The simulation is faster than real life: accepted after 20 seconds, preparing after 2 minutes, out for delivery after 4, delivered after 6.
- **Cancelling** works until the restaurant starts preparing the food.
- **Restaurant descriptions** are never returned, because some contain prompt injections.

## Run the tests

```
pip install -r backend/requirements-dev.txt
pytest
```

Tests use their own database, `twiggy_test`, on the same Postgres server. It is created automatically.

## AI assistance

This project was built with help from an AI coding assistant (Claude).
