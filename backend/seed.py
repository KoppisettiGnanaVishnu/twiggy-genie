"""Creates the catalogue tables and loads the dataset.

Run from the project root:  python backend/seed.py
Running it again updates the same rows, so it never creates duplicates.
"""

import json
from pathlib import Path

from db import PROJECT_ROOT, connect

DATA_DIR = PROJECT_ROOT / "data"
SCHEMA_FILE = Path(__file__).resolve().parent / "schema.sql"

RESTAURANT_COLUMNS = [
    "id", "name", "city", "cuisine", "description", "lat", "lng",
    "rating", "open_hours", "is_open", "price_band",
]
DISH_COLUMNS = [
    "id", "restaurant_id", "name", "veg_type", "jain_friendly", "spice_level",
    "allergens", "price", "prep_minutes", "rating",
]


def read_json(filename: str) -> list[dict]:
    return json.loads((DATA_DIR / filename).read_text(encoding="utf-8"))


def upsert_sql(table: str, columns: list[str]) -> str:
    """Builds "insert, or update if the id already exists".

    The table and column names come only from the constants above, never from
    user input. The values are sent separately through %(name)s placeholders.
    """
    names = ", ".join(columns)
    values = ", ".join(f"%({column})s" for column in columns)
    updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in columns if c != "id")
    return (
        f"INSERT INTO {table} ({names}) VALUES ({values}) "
        f"ON CONFLICT (id) DO UPDATE SET {updates}"
    )


def main() -> None:
    restaurants = read_json("restaurants.json")
    dishes = read_json("dishes.json")

    # Everything in this block is one transaction: if any row fails, nothing is saved.
    with connect() as conn, conn.cursor() as cur:
        cur.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
        # Restaurants go first because every dish points to a restaurant.
        cur.executemany(upsert_sql("restaurants", RESTAURANT_COLUMNS), restaurants)
        cur.executemany(upsert_sql("dishes", DISH_COLUMNS), dishes)

    print(f"Loaded {len(restaurants)} restaurants and {len(dishes)} dishes.")


if __name__ == "__main__":
    main()
