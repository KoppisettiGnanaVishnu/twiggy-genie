# Architecture

## The big picture

```mermaid
flowchart LR
    subgraph clients [Who can order]
        Web["Genie website<br/>Next.js"]
        Ext["Claude, Cursor,<br/>MCP Inspector"]
    end
    subgraph server [One FastAPI server on Vercel, Singapore]
        API["Commerce API<br/>/api/*"]
        Chat["Genie agent<br/>/api/chat"]
        MCP["MCP server<br/>/mcp"]
        Core["core/<br/>the rulebook"]
    end
    LLM["AI models<br/>Gemini, then Groq"]
    DB[("Postgres<br/>Neon, Singapore")]

    Web -- "REST + server-sent events" --> API
    Web -- "server-sent events" --> Chat
    Ext -- "Streamable HTTP + bearer token" --> MCP
    Chat -- "MCP, with the user's own token" --> MCP
    Chat <--> LLM
    API --> Core
    MCP --> Core
    Core --> DB
```

The main idea: **every rule lives once, in `core/`**. The website, Genie and outside assistants all pass through it, so none of them can skip a rule, and an AI model is never what keeps a user safe.

| Folder | Job |
|---|---|
| `backend/core/` | Search, cart, orders, diet and allergen rules. Knows nothing about HTTP, MCP or AI |
| `backend/api/` | Thin web routes that call `core/` |
| `backend/mcp_server.py` | Nine thin MCP tools that call `core/` |
| `backend/genie/` | The agent loop, model fallback and word rules |
| `backend/run_evals.py` | Plays the sample intents against a real server and marks them |
| `frontend/` | The website: chat, live bill, menus, order tracking |

## What happens when a user orders

```mermaid
sequenceDiagram
    actor U as User
    participant G as Genie (code)
    participant M as AI model
    participant T as MCP tools
    U->>G: "something spicy under 300, no peanuts"
    G->>T: save "peanut" for this order (word rules, no AI)
    G->>M: message, facts, tool list
    M->>G: search, add to cart, preview
    G->>T: runs each tool, streams each step to the user
    T-->>G: preview + confirmation id
    Note over G,M: The id is kept on the server.<br/>The model never sees it.
    G-->>U: bill and "Shall I place it?"
    U->>G: "yes"
    G->>G: Is this a clear yes to an earlier preview?
    G->>T: place_order(confirmation id)
    T->>T: Check: valid, unused, unexpired, same cart?
    T-->>U: placed, then live status updates
```

## Data model

```mermaid
erDiagram
    restaurants ||--|{ dishes : serves
    users ||--|| profiles : has
    users ||--o{ tokens : "signs in with"
    users ||--o| carts : fills
    carts ||--o{ cart_items : holds
    dishes ||--o{ cart_items : "is in"
    users ||--o{ confirmations : "agrees through"
    confirmations ||--o| orders : "allows one"
    users ||--o{ orders : places
    orders ||--|{ order_items : "keeps a copy of"
    users ||--o{ conversations : has
    conversations ||--o{ messages : contains
    carts ||--o| group_links : "is shared by"
    group_links ||--o{ group_guests : invites
    group_guests ||--o{ group_picks : chooses
    cart_items ||--o{ group_picks : "came from"
```

- **`profiles`**: diet, allergens, city, address, budget. The database itself rejects unknown allergen names, so a typo can't hide an allergen.
- **`carts.extra_allergens`**: allergens said in chat. They apply until that order is placed.
- **`confirmations.fingerprint`**: a hash of everything the user was shown: dishes, prices, address, diet and allergens.
- **`orders.confirmation_id`** is unique, so one confirmation can never create two orders.
- **`order_items`** copies names and prices, so old orders never change.
- **`group_links`** belongs to the cart. Placing the order or emptying the cart deletes the cart, and the database then removes the link, its guests and their picks. No clean-up code can be forgotten.
- **`tokens`** stores only hashes. A leaked database doesn't leak logins.

## Guardrails, and where they live

| Risk | What stops it | Where |
|---|---|---|
| Unsafe dish | One function checks diet and allergens for search, menus, cart and orders | `core/safety.py` |
| Ordering without consent | A confirmation id that expires in 10 minutes, works once and matches one exact cart | `core/orders.py` |
| The model confirming for the user | `place_order` is blocked unless the user clearly said yes to a preview from an earlier message | `genie/agent.py` |
| The model not ordering after a "yes" | A plain yes to a bill never reaches a model. Code places the order | `genie/agent.py` |
| A friend adding something unsafe in a group order | The dish is checked for the friend and for the host | `core/groups.py` |
| A friend changing the cart behind an open bill | The cart no longer matches the confirmation, so `place_order` refuses | `core/orders.py` |
| An assistant putting a whole wish in `query` ("jain dinner, dairy-free") | Diets and allergens in it become filters. They can only make a search stricter | `core/catalogue.py` |
| A total above ₹2,000 | The first confirmation returns a second id, so the user is asked again | `core/orders.py` |
| Prompt injection in descriptions | The text is never loaded from the database, so no model can read it | `core/catalogue.py` |
| The model missing "no peanuts" | Word rules find allergens too. They can only make an order stricter | `genie/understand.py` |
| The model going over "under 300" | Word rules find the limit. Code adds it to searches and undoes a dish that goes over it | `genie/agent.py` |
| A misspelt tool input | Refused. Ignoring it could silently switch off an allergy filter | `mcp_server.py` |
| The model faking a swap | A preview is refused until the old dish is gone and a new one is in the cart | `genie/agent.py` |
| The model showing its reasoning | The first words of each reply are checked, and a bad reply goes to the next model | `genie/llm.py` |

## When things fail

- **A model is busy or over its limit:** the next one of six takes over, even in the middle of an order. If all are resting but one is due back within 15 seconds, Genie waits for it.
- **Every model is down after a preview:** a plain "yes" still places the order, because that step never uses AI. The menus and checkout also work without AI.
- **The server restarts:** nothing is lost. Order status is worked out from the order's age, and chats are in the database.
- **The tracking stream ends** (Vercel limits how long a request may run): the website reconnects by itself.

## Trade-offs

| Choice | Why | What it costs |
|---|---|---|
| Genie calls our MCP server like any outside client | Proves the tools are enough, and gives Genie no special powers | Slightly slower than calling functions directly |
| Our own agent loop, not a framework | About 400 readable lines, with full control over confirmations | We maintain retries and streaming ourselves |
| Free AI models with fallback | No running cost | Slower at busy times, and smaller models need more guardrails |
| Filtering a city's dishes in Python | We can say exactly which filter left nothing and what would fit | Fine for 500 dishes a city. At 100,000 this should move into SQL |
| Order status worked out from time | No background job, which suits serverless hosting | A real kitchen would need stored status events |
| Server-sent events, not WebSockets | One-way updates are all we need, and they work on Vercel | The website must reconnect during long orders |
| Bearer tokens, not OAuth | The brief asks for them, and every MCP client accepts them | Users paste a token instead of clicking "Allow" |
| Straight-line distance at 25 km/h | No maps service needed | Delivery times are estimates |

## What I would do next

1. OAuth for MCP, so assistants can connect with one click.
2. A shared daily limit for guests, because each guest currently gets their own.
3. Let each friend in a group order pay their own share.
4. Move search into SQL with full-text matching.
