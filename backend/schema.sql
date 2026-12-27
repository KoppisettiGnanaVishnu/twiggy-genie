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

-- ---------------------------------------------------------------------------
-- Carts and orders
-- ---------------------------------------------------------------------------

-- One cart per user, holding dishes from one restaurant.
CREATE TABLE IF NOT EXISTS carts (
    user_id         UUID PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    -- Allergens the user mentioned for this order only, on top of their profile.
    extra_allergens TEXT[] NOT NULL DEFAULT '{}' CHECK (
        extra_allergens <@ ARRAY['dairy', 'egg', 'gluten', 'peanut', 'shellfish', 'soy', 'tree_nut']
    )
);

CREATE TABLE IF NOT EXISTS cart_items (
    user_id  UUID NOT NULL REFERENCES carts (user_id) ON DELETE CASCADE,
    dish_id  TEXT NOT NULL REFERENCES dishes (id),
    quantity SMALLINT NOT NULL CHECK (quantity BETWEEN 1 AND 50),
    PRIMARY KEY (user_id, dish_id)
);

-- Proof that the user was shown an exact order. place_order needs one.
CREATE TABLE IF NOT EXISTS confirmations (
    id          TEXT PRIMARY KEY,
    user_id     UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    fingerprint TEXT NOT NULL,                      -- hash of everything the user was shown
    is_second   BOOLEAN NOT NULL,                   -- TRUE after being asked again above ₹2,000
    expires_at  TIMESTAMPTZ NOT NULL,
    used_at     TIMESTAMPTZ
);

-- Names, prices and address are copies, so later changes never rewrite old orders.
CREATE TABLE IF NOT EXISTS orders (
    id              TEXT PRIMARY KEY,
    user_id         UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    confirmation_id TEXT NOT NULL UNIQUE REFERENCES confirmations (id),
    restaurant_id   TEXT NOT NULL REFERENCES restaurants (id),
    restaurant_name TEXT NOT NULL,
    address         TEXT NOT NULL,
    subtotal        INTEGER NOT NULL CHECK (subtotal > 0),
    delivery_fee    INTEGER NOT NULL CHECK (delivery_fee >= 0),
    total           INTEGER NOT NULL CHECK (total = subtotal + delivery_fee),
    eta_minutes     SMALLINT NOT NULL,
    placed_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    cancelled_at    TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_orders_user ON orders (user_id, placed_at DESC);

CREATE TABLE IF NOT EXISTS order_items (
    order_id TEXT NOT NULL REFERENCES orders (id) ON DELETE CASCADE,
    dish_id  TEXT NOT NULL REFERENCES dishes (id),
    name     TEXT NOT NULL,
    price    INTEGER NOT NULL,
    quantity SMALLINT NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (order_id, dish_id)
);

-- ---------------------------------------------------------------------------
-- Group orders: friends add dishes to one person's cart through a secret link
-- ---------------------------------------------------------------------------

-- The link belongs to the cart. Placing the order or emptying the cart deletes the cart, so the
-- link, its guests and their picks end by themselves.
CREATE TABLE IF NOT EXISTS group_links (
    code          TEXT PRIMARY KEY,               -- 128 random bits, so it can't be guessed
    user_id       UUID NOT NULL UNIQUE REFERENCES carts (user_id) ON DELETE CASCADE,
    host_name     TEXT NOT NULL,
    restaurant_id TEXT NOT NULL REFERENCES restaurants (id),
    expires_at    TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS group_guests (
    id        TEXT PRIMARY KEY,                   -- secret: only that guest's browser has it
    code      TEXT NOT NULL REFERENCES group_links (code) ON DELETE CASCADE,
    name      TEXT NOT NULL,                      -- UNTRUSTED TEXT: never put it in a prompt
    diet      TEXT NOT NULL CHECK (diet IN ('veg', 'jain', 'eggetarian', 'nonveg')),
    allergens TEXT[] NOT NULL CHECK (
        allergens <@ ARRAY['dairy', 'egg', 'gluten', 'peanut', 'shellfish', 'soy', 'tree_nut']
    )
);
CREATE INDEX IF NOT EXISTS idx_group_guests_code ON group_guests (code);

-- Who picked what. The dishes themselves are in cart_items, like any other dish.
CREATE TABLE IF NOT EXISTS group_picks (
    guest_id TEXT NOT NULL REFERENCES group_guests (id) ON DELETE CASCADE,
    user_id  UUID NOT NULL,                       -- the host, whose cart holds the dish
    dish_id  TEXT NOT NULL,
    quantity SMALLINT NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (guest_id, dish_id),
    FOREIGN KEY (user_id, dish_id) REFERENCES cart_items (user_id, dish_id) ON DELETE CASCADE
);

-- ---------------------------------------------------------------------------
-- Genie's chat
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS conversations (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    state      JSONB NOT NULL DEFAULT '{}',   -- what our code remembers between messages
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_conversations_user ON conversations (user_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS messages (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conversation_id UUID NOT NULL REFERENCES conversations (id) ON DELETE CASCADE,
    role            TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    text            TEXT NOT NULL,
    steps           JSONB NOT NULL DEFAULT '[]',   -- the tool calls shown to the user
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages (conversation_id, id);
