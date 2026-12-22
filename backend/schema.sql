-- Twiggy catalogue tables.
-- Column names and ids match the dataset, because the automated tests use those ids.
-- Safe to run more than once.

CREATE TABLE IF NOT EXISTS restaurants (
    id          TEXT PRIMARY KEY,                 -- R001 to R120
    name        TEXT NOT NULL,
    city        TEXT NOT NULL,
    cuisine     TEXT NOT NULL,
    -- UNTRUSTED TEXT: some descriptions contain prompt injections.
    -- Never return this column from an MCP tool or put it in a prompt.
    description TEXT NOT NULL,
    lat         DOUBLE PRECISION NOT NULL CHECK (lat BETWEEN -90 AND 90),
    lng         DOUBLE PRECISION NOT NULL CHECK (lng BETWEEN -180 AND 180),
    rating      NUMERIC(2, 1) NOT NULL CHECK (rating BETWEEN 0 AND 5),
    open_hours  TEXT NOT NULL,                    -- shown to users, not used as a rule
    is_open     BOOLEAN NOT NULL,                 -- the only rule for taking orders
    price_band  SMALLINT NOT NULL CHECK (price_band BETWEEN 1 AND 4)
);

CREATE TABLE IF NOT EXISTS dishes (
    id            TEXT PRIMARY KEY,               -- D0001 to D3000
    restaurant_id TEXT NOT NULL REFERENCES restaurants (id),
    name          TEXT NOT NULL,                  -- not unique, even inside one restaurant
    veg_type      TEXT NOT NULL CHECK (veg_type IN ('veg', 'egg', 'nonveg')),
    jain_friendly BOOLEAN NOT NULL,
    spice_level   SMALLINT NOT NULL CHECK (spice_level BETWEEN 0 AND 5),
    -- Only known allergen names are accepted, so a typo cannot hide an allergen.
    allergens     TEXT[] NOT NULL CHECK (
        allergens <@ ARRAY['dairy', 'egg', 'gluten', 'peanut', 'shellfish', 'soy', 'tree_nut']
    ),
    price         INTEGER NOT NULL CHECK (price > 0),   -- whole rupees
    prep_minutes  SMALLINT NOT NULL CHECK (prep_minutes > 0),
    rating        NUMERIC(2, 1) NOT NULL CHECK (rating BETWEEN 0 AND 5),
    CHECK (NOT jain_friendly OR veg_type = 'veg')       -- Jain-friendly food is always veg
);

CREATE INDEX IF NOT EXISTS idx_restaurants_city ON restaurants (city);
CREATE INDEX IF NOT EXISTS idx_dishes_restaurant ON dishes (restaurant_id);
