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

-- ---------------------------------------------------------------------------
-- Users
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS users (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email         TEXT UNIQUE CHECK (email = lower(email)),
    password_hash TEXT,
    is_eval       BOOLEAN NOT NULL DEFAULT FALSE,      -- made by POST /api/eval/token
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- Real users must have a login. Test users never do.
    CHECK (is_eval OR (email IS NOT NULL AND password_hash IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS profiles (
    user_id        UUID PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    diet           TEXT NOT NULL CHECK (diet IN ('veg', 'jain', 'eggetarian', 'nonveg')),
    allergens      TEXT[] NOT NULL CHECK (
        allergens <@ ARRAY['dairy', 'egg', 'gluten', 'peanut', 'shellfish', 'soy', 'tree_nut']
    ),
    city           TEXT NOT NULL,
    address        TEXT NOT NULL,
    lat            DOUBLE PRECISION NOT NULL,
    lng            DOUBLE PRECISION NOT NULL,
    default_budget INTEGER CHECK (default_budget > 0)  -- rupees; NULL means no budget set
);

-- Only a hash of each token is stored, so a leaked database does not leak logins.
CREATE TABLE IF NOT EXISTS tokens (
    token_hash TEXT PRIMARY KEY,
    user_id    UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    kind       TEXT NOT NULL CHECK (kind IN ('web', 'mcp', 'eval')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tokens_user ON tokens (user_id);

-- Used to slow down password guessing.
CREATE TABLE IF NOT EXISTS login_failures (
    email     TEXT NOT NULL,
    failed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_login_failures ON login_failures (email, failed_at);
