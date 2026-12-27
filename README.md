# 🍛 Twiggy Genie

### An MCP-Native Conversational Food Ordering Platform for India

**Don't browse menus. Just tell Genie what you want.**

Twiggy Genie is an AI-powered conversational food delivery platform where users can discover restaurants, explore menus, customize carts, and place food orders using natural language in **English or Hinglish**.

Instead of navigating multiple screens and filters, users can simply say:

> "Mujhe ₹300 ke andar kuch spicy vegetarian food chahiye, no peanuts."

Genie understands the request, searches restaurants, checks dietary restrictions, builds the cart, presents the exact bill, and waits for explicit confirmation before placing the order.

Built as a solo project for **Round 2 – AI Engineer (Build Track) of India AI Open**.

<p align="center">
  <a href="https://twiggy-genie-ashy-nu.vercel.app"><strong>🌐 Live Application</strong></a> •
  <a href="https://twiggy-genie-api-sooty.vercel.app/mcp"><strong>🔌 MCP Server</strong></a> •
  <a href="ARCHITECTURE.md"><strong>🏗️ Architecture</strong></a>
</p>

---

## 🚀 What Makes Twiggy Genie Different?

Most conversational shopping applications rely heavily on an LLM to interpret requests and decide what actions to take.

Twiggy Genie takes a different approach:

**The AI decides what the user wants. Deterministic backend code decides what is allowed.**

The language model handles natural-language understanding, food discovery, and conversational responses. Critical operations such as allergy enforcement, budget validation, and order authorization are handled independently by application code.

This separation makes the ordering workflow more predictable, even when the underlying AI model changes or reaches its usage limit.

---

## 🏗️ System Architecture

Twiggy Genie consists of three independently structured components sharing the same commerce capabilities.

### 1. Twiggy Commerce API

A backend commerce system built using FastAPI and PostgreSQL.

It provides the core functionality:

- User registration, authentication, and profiles.
- Restaurant discovery and menu search.
- Dish filtering by cuisine, price, rating, spice level, and delivery time.
- Shopping cart management.
- Order creation and lifecycle management.
- Simulated live order tracking.
- Dietary preference and allergen validation.

**Dataset:**
- 120 restaurants.
- 3,000 dishes.
- 6 Indian cities.

### 2. Twiggy MCP Server

A Model Context Protocol (MCP) server that exposes the commerce capabilities as nine typed tools.

This allows external AI assistants such as Claude and Cursor to interact with Twiggy Genie without depending on the Genie website.

| MCP Tool | Responsibility |
|---|---|
| `search_restaurants` | Discover restaurants and suitable dishes |
| `get_menu` | Retrieve restaurant menus |
| `add_to_cart` | Add dishes to the shopping cart |
| `update_cart_item` | Update quantities or remove items |
| `view_cart` | Retrieve cart contents and totals |
| `preview_order` | Generate an exact bill and confirmation ID |
| `place_order` | Place an authorized order |
| `track_order` | Retrieve order status |
| `cancel_order` | Cancel an eligible order |

**Authentication:** Every MCP request requires a user-specific bearer token.

**Protocol:** Streamable HTTP.

### 3. Genie – Conversational AI Agent

Genie is the Next.js application that provides the user-facing conversational ordering experience.

The agent uses a custom-built orchestration loop rather than relying on an agent framework.

Its workflow:

1. Understand the user's natural-language request.
2. Identify food preferences, budget, location, and restrictions.
3. Ask a clarification question when essential information is missing.
4. Select and invoke the appropriate MCP tools.
5. Search restaurants and retrieve suitable dishes.
6. Build or update the shopping cart.
7. Present the order preview and exact bill.
8. Place the order only after explicit confirmation.

Genie communicates with the same MCP server available to external clients. It does not have a separate privileged ordering mechanism.

---

## 🛡️ Safety and Reliability by Design

The most important engineering decision in Twiggy Genie is separating probabilistic AI decisions from deterministic business rules.

### 1. Dietary and Allergen Enforcement

Every dish is checked against the user's dietary preferences and allergen restrictions.

Validation happens across:

- Restaurant and dish search.
- Menu retrieval.
- Cart additions and updates.
- Final order validation.

A dish that violates a user's restrictions cannot be ordered simply because an LLM recommends it.

### 2. Two-Step Order Confirmation

Placing an order requires two distinct stages.

**Step 1 – Preview**

The backend generates an exact bill and a confirmation ID.

**Step 2 – Confirmation**

The user explicitly agrees to the preview before the order can be placed.

The confirmation mechanism enforces:

- Confirmation IDs expire after 10 minutes.
- Each ID can only be used once.
- IDs are tied to the authenticated user.
- Any relevant change to the cart, price, address, or dietary constraints invalidates the previous confirmation.
- Orders above ₹2,000 require an additional confirmation.

In the Genie workflow, the confirmation ID remains server-side and is never exposed to the language model.

### 3. Deterministic Spending Limits

A request such as:

> "Find me a dessert under ₹150."

is not treated as a suggestion to the AI.

Application code extracts the spending constraint, applies it to searches, and validates the resulting cart.

This prevents a model from silently ignoring the user's budget.

### 4. Prompt Injection Protection

Restaurant descriptions are not exposed to the language model.

This prevents potentially malicious instructions embedded in restaurant-provided content from influencing the agent's behavior.

### 5. Model Failover

Genie uses free Gemini and Groq models with automatic fallback.

When a model is busy or reaches its usage limit, the agent attempts the next available model.

The business rules remain enforced independently of which model is currently responding.

---

## ✨ Features

| Feature | Description |
|---|---|
| Conversational ordering | Order food using natural language |
| Hinglish support | Communicate in English or Hinglish |
| Voice interaction | Browser-based voice input and output |
| Restaurant discovery | Search across 120 restaurants |
| Complete food catalog | Browse 3,000 dishes with food photos |
| Dietary preferences | Vegetarian and other supported dietary restrictions |
| Allergen protection | Enforce user-specific allergen restrictions |
| Smart budget handling | Respect spending limits expressed in chat |
| Secure checkout | Two-step preview and confirmation |
| Group ordering | Invite friends through a shared link |
| My Usual | Discover suggestions based on previous orders |
| Live tracking | View simulated order progress |
| Model fallback | Switch between Gemini and Groq |
| MCP integration | Order through external AI assistants |
| Streaming responses | Receive responses with readable tool activity |

### Group Ordering

Twiggy Genie also supports collaborative food ordering.

1. A user creates a group order and shares a link.
2. Friends open the link without creating an account.
3. Each participant selects dishes and specifies dietary restrictions.
4. Their selections appear in the host's cart.
5. The host reviews the final bill and places the order.

Only the host can place the order. Dietary restrictions are enforced for both participants and the host.

---

## 🧪 Evaluation and Testing

Reliability is measured through automated tests and a separate end-to-end evaluation system.

### Backend Tests

**234 backend tests** covering core application functionality, MCP tools, ordering workflows, and safety rules.

### End-to-End Agent Evaluation

Twiggy Genie includes a custom evaluation script that executes 40 sample user requests against the deployed backend.

The evaluator:

- Creates fresh test users.
- Simulates multi-turn conversations.
- Executes actual MCP tool workflows.
- Checks carts and placed orders against expected results.
- Validates spending limits and other constraints.
- Uses deterministic application code to evaluate results rather than asking another LLM to judge the responses.

### Latest Evaluation Results

<details>
<summary><strong>Latest run – 27 December 2026</strong></summary>

| Metric | Result |
|---|---:|
| Successful tasks | 40 / 40 |
| Task success rate | 100% |
| Constraint violations | 0 |
| Average tool calls per task | 2.3 |
| Median message latency | 2.8 seconds |
| 95th percentile latency | 10.4 seconds |
| Actual AI cost | $0 (free-tier usage) |

</details>

### Engineering Through Iteration

Earlier evaluation runs exposed failures that were used to improve the system.

For example, one evaluation offered a ₹156 order when the user had requested a dessert under ₹150.

The root cause was that the spending limit was being enforced primarily through the model's interpretation.

**The fix:** Move budget extraction and enforcement into deterministic application code.

Subsequent evaluations passed all 40 scenarios with zero constraint violations.

Evaluation results are available in:

- `evals/results.json`
- `evals/results.md`

*Evaluation results represent a specific run, not a guarantee that free AI providers will always be available or that every possible user request will succeed.*

---

## 🛠️ Technology Stack

| Component | Technologies |
|---|---|
| Backend | Python, FastAPI |
| Database | PostgreSQL, Neon |
| Frontend | Next.js, React |
| MCP Integration | Model Context Protocol, Python SDK |
| AI Models | Google Gemini, Groq |
| Agent Architecture | Custom orchestration loop |
| Authentication | Bearer token authentication |
| API Communication | REST, Streamable HTTP |
| Deployment | Vercel |
| Testing | Pytest, custom evaluation scripts |
| Voice | Browser speech recognition and synthesis |

---

## 📁 Project Structure

```text
twiggy-genie/
│
├── backend/
│   ├── core/             # Core business logic and safety rules
│   ├── genie/             # Conversational agent and model handling
│   ├── mcp/               # MCP server and tool definitions
│   ├── routes/            # FastAPI endpoints
│   ├── tests/             # Backend test suite
│   ├── main.py            # API entry point
│   ├── seed.py            # Database initialization
│   └── run_evals.py       # Agent evaluation runner
│
├── frontend/
│   ├── app/               # Next.js application
│   ├── components/        # UI components
│   ├── lib/               # Frontend utilities and data
│   └── public/            # Static assets
│
├── data/                  # Restaurant and dish datasets
├── evals/                 # Evaluation scenarios and results
│
├── ARCHITECTURE.md        # Detailed architecture documentation
├── .env.example           # Environment configuration template
├── pytest.ini
└── README.md
```

---

## ⚙️ Getting Started

### Prerequisites

- Python 3.10+
- Node.js 20.9+
- PostgreSQL database
- Gemini API key and/or Groq API key

### 1. Clone the Repository

```bash
git clone https://github.com/KoppisettiGnanaVishnu/twiggy-genie.git

cd twiggy-genie
```

### 2. Configure the Backend

Create and activate a virtual environment:

```bash
python -m venv .venv

# macOS / Linux
source .venv/bin/activate

# Windows
.venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r backend/requirements.txt
```

Configure the environment:

```bash
cp .env.example .env
```

Set the required environment variables in `.env`:

```env
DATABASE_URL=your_postgresql_connection_string

GEMINI_API_KEY=your_gemini_api_key

GROQ_API_KEY=your_groq_api_key
```

You can configure one or both AI providers.

### 3. Initialize the Database

```bash
python backend/seed.py

python backend/check_data.py
```

This initializes the database and loads the restaurant and dish dataset.

### 4. Start the Backend

```bash
uvicorn main:app --app-dir backend --reload
```

Backend API:

```text
http://127.0.0.1:8000
```

Interactive API documentation:

```text
http://127.0.0.1:8000/docs
```

### 5. Start the Frontend

Open another terminal:

```bash
cd frontend

npm install

cp .env.example .env.local

npm run dev
```

Open:

```text
http://localhost:3000
```

The frontend uses the deployed backend by default unless a local API URL is configured.

---

## 🔌 Connecting External AI Assistants

Twiggy Genie is not limited to its own website.

Any compatible MCP client can interact with the commerce platform using the MCP endpoint and a user-specific bearer token.

**Production MCP endpoint:**

```text
https://twiggy-genie-api-sooty.vercel.app/mcp
```

### Generate a Test Bearer Token

With the backend running locally:

```bash
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Bengaluru",
    "budget": 500
  }'
```

Use the returned token for authenticated MCP requests.

### Connect with Cursor

Add the following configuration to your Cursor MCP configuration file:

`~/.cursor/mcp.json`

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "https://twiggy-genie-api-sooty.vercel.app/mcp",
      "headers": {
        "Authorization": "Bearer YOUR_TOKEN"
      }
    }
  }
}
```

Replace `YOUR_TOKEN` with your generated bearer token.

### Connect with Claude Desktop

Using `mcp-remote`:

```json
{
  "mcpServers": {
    "twiggy": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "https://twiggy-genie-api-sooty.vercel.app/mcp",
        "--header",
        "Authorization: Bearer YOUR_TOKEN"
      ]
    }
  }
}
```

### Verify Using MCP Inspector

```bash
npx @modelcontextprotocol/inspector \
  --cli https://twiggy-genie-api-sooty.vercel.app/mcp \
  --transport http \
  --header "Authorization: Bearer YOUR_TOKEN" \
  --method tools/list
```

You should see the nine available commerce tools.

---

## 🧪 Running Tests and Evaluations

Run the backend test suite:

```bash
pip install -r backend/requirements-dev.txt

pytest
```

Run the end-to-end evaluation against the deployed backend:

```bash
python backend/run_evals.py \
  https://twiggy-genie-api-sooty.vercel.app
```

Run selected evaluation scenarios:

```bash
python backend/run_evals.py \
  https://twiggy-genie-api-sooty.vercel.app \
  --ids 1,5,6
```

---

## ☁️ Deployment Architecture

The application is deployed using Vercel and Neon.

| Service | Deployment |
|---|---|
| Frontend | Vercel |
| Backend API | Vercel |
| MCP Server | Served through the backend |
| PostgreSQL | Neon (Singapore region) |
| AI Inference | Gemini and Groq APIs |

The backend and frontend are deployed as separate Vercel projects.

The database is hosted on Neon in Singapore, aligned with the backend deployment region to reduce database request latency.

---

## ⚠️ Current Limitations

Twiggy Genie is a functional prototype with simulated commerce operations.

- **Payments:** Real payment gateway integration is not included.
- **Delivery:** Delivery times and order progression are simulated estimates.
- **AI availability:** Free Gemini and Groq tiers have usage and rate limits.
- **Restaurant data:** The platform uses a prepared dataset rather than live restaurant inventory.
- **External MCP clients:** The server can authorize tool calls, but an external assistant is responsible for presenting the preview and obtaining the user's explicit consent.

These limitations are intentional and distinguish the current prototype from a production food delivery service.

---

## 🔮 Future Scope

- Integrate real payment gateways.
- Connect live restaurant menus and inventory.
- Integrate real-time delivery partner tracking.
- Improve multilingual conversational support.
- Add production-grade monitoring and observability.
- Expand restaurant coverage across additional Indian cities.
- Improve model routing and resilience under high traffic.

---

## 👨‍💻 Project Information

| Detail | Information |
|---|---|
| Project | Twiggy Genie |
| Development | Solo project |
| Competition | India AI Open |
| Round | Round 2 |
| Track | AI Engineer – Build |
| Category | Conversational Commerce / MCP |
| Status | Deployed working prototype |

### Links

- **Live Website:** https://twiggy-genie-ashy-nu.vercel.app
- **MCP Endpoint:** https://twiggy-genie-api-sooty.vercel.app/mcp
- **GitHub Repository:** https://github.com/KoppisettiGnanaVishnu/twiggy-genie
- **Architecture Documentation:** [ARCHITECTURE.md](ARCHITECTURE.md)

---

**Twiggy Genie — Food ordering should feel like having a conversation, not filling out a form.** 🍛

