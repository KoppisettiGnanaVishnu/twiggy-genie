"""Confirms that the database holds exactly what the dataset should contain.

Run from the project root:  python backend/check_data.py
Exits with an error code if any check fails.
"""

import sys

from db import connect

# (what we check, query that returns one number, expected number)
CHECKS = [
    ("restaurants", "SELECT count(*) FROM restaurants", 120),
    ("cities", "SELECT count(DISTINCT city) FROM restaurants", 6),
    ("closed restaurants", "SELECT count(*) FROM restaurants WHERE NOT is_open", 9),
    ("dishes", "SELECT count(*) FROM dishes", 3000),
    (
        "restaurants without exactly 25 dishes",
        """SELECT count(*) FROM (
               SELECT r.id FROM restaurants r LEFT JOIN dishes d ON d.restaurant_id = r.id
               GROUP BY r.id HAVING count(d.id) <> 25
           ) AS wrong""",
        0,
    ),
    ("veg dishes", "SELECT count(*) FROM dishes WHERE veg_type = 'veg'", 2032),
    ("egg dishes", "SELECT count(*) FROM dishes WHERE veg_type = 'egg'", 193),
    ("non-veg dishes", "SELECT count(*) FROM dishes WHERE veg_type = 'nonveg'", 775),
    ("Jain-friendly dishes", "SELECT count(*) FROM dishes WHERE jain_friendly", 768),
    ("dishes with peanut", "SELECT count(*) FROM dishes WHERE 'peanut' = ANY (allergens)", 372),
    (
        "Chinese dishes without soy",
        """SELECT count(*) FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id
           WHERE r.cuisine = 'Chinese' AND NOT 'soy' = ANY (d.allergens)""",
        0,
    ),
]


def main() -> None:
    failures = 0
    with connect() as conn, conn.cursor() as cur:
        for label, query, expected in CHECKS:
            actual = cur.execute(query).fetchone()[0]
            passed = actual == expected
            failures += not passed
            print(f"{'PASS' if passed else 'FAIL'}  {label}: {actual} (expected {expected})")

    print(f"\n{len(CHECKS) - failures} of {len(CHECKS)} checks passed.")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
