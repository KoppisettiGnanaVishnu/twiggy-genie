# Twiggy Genie

Order food from any AI assistant, over MCP.

**Status: in progress.** Phase 1 (catalogue database) is done.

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

## AI assistance

This project was built with help from an AI coding assistant (Claude).
