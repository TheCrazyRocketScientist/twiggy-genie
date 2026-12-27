# Architecture

One FastAPI process serves everything: the commerce API, the MCP server at `/mcp`, the Genie agent's chat
endpoint and the web page. Postgres (Neon) holds all state. The LLM is called through OpenRouter.

```mermaid
flowchart LR
    subgraph clients[Clients]
        UI["Genie web app<br/>(React, built into app/static, served at /)"]
        EXT["Any MCP client<br/>(Claude, Cursor, MCP Inspector,<br/>the hidden tests)"]
    end

    subgraph app["FastAPI app on Render (Singapore)"]
        CHAT["/api/chat (SSE)<br/>/api/cart, /api/orders/*"]
        ACC["/api/auth/*, /api/me<br/>/api/eval/token"]
        AGENT["Genie agent loop<br/>app/agent.py<br/>+ confirmation gate"]
        MCP["MCP server /mcp<br/>app/mcp_server.py<br/>bearer auth per request"]
        CORE["Commerce core<br/>app/commerce.py<br/>+ guardrails.py"]
    end

    DB[("Neon Postgres<br/>(Singapore)")]
    LLM["OpenRouter<br/>deepseek-v4.1-flash"]

    UI -->|bearer token| CHAT
    UI --> ACC
    CHAT --> AGENT
    AGENT -->|"MCP over HTTP,<br/>user's own token"| MCP
    AGENT <-->|tool calling| LLM
    EXT -->|"MCP, bearer token"| MCP
    MCP --> CORE
    CHAT --> CORE
    ACC --> DB
    CORE --> DB
```

**The key decision: Genie is just another MCP client.** It doesn't import the commerce functions. Instead it
opens an MCP connection to its own server's `/mcp` with the signed-in user's token, so it goes through exactly
the path that external assistants and the hidden tests use. Every rule is enforced below the MCP layer, so
the same checks apply whoever is calling.

## Where each rule is enforced

| Rule | Enforced in | How |
|---|---|---|
| Diet and allergens | `guardrails.block_reason`, called by search, menu, add, preview **and again at place** | Search hides unsafe dishes; menu marks them `available=false`; add/preview/place refuse with `DIET_CONFLICT` / `ALLERGEN_CONFLICT`. Place re-checks against the *current* profile. In a group order, `commerce._portion_blocks` checks each portion against the person who eats it (see below). |
| No order without a preview | `commerce.place_order` | Needs a confirmation id from `preview_order`. It must be the user's own, unused, unexpired (10 min), and taken from the current cart version. |
| No order without the user's "yes" | `agent.gate_place_order` (Genie only) | Before Genie's `place_order` reaches the server, code checks three things: the latest user message is a plain yes, the id is from the latest preview, and that preview was shown in an earlier message. A number in the yes counts only if it is the preview total: "yes ₹272" confirms, "yes 2" is a change. |
| Ask again above ₹2,000 or above the user's budget | Server: `HIGH_VALUE_ACK_REQUIRED` until `high_value_ack=true`. Genie gate: ack only after the server asked *and* the user said yes again. | Asking for the ack doesn't use up the id. |
| Closed / out-of-city restaurants | `commerce._check_orderable` | Checked at add, preview and place. |
| Injected restaurant text | `sanitize.py` when seeding | Sentences that look like instructions are dropped from descriptions before any client can see them (8 of 120 restaurants). The raw text stays in the dataset file. |
| One user's data | Every query is scoped to the token's `user_id` | Another user's confirmation id gets the same error as a made-up one (`CONFIRMATION_INVALID`), so ids aren't probeable. |
| Model spend (denial-of-wallet) | `api_chat._check_limits`, `api_voice._limit` | `/api/chat` refuses before any model call above 10 turns/min per user or past the daily budget (`CHAT_DAILY_BUDGET_USD`). Spend is added after every model call, so a turn cut short by a disconnect still counts. Voice is limited to 20 calls/min per user and `VOICE_DAILY_CALLS` a day in total. Eval tokens need no login, so the global caps are what bound spend; per-user limits alone do not. |
| "Nothing exists" claims | `commerce.search_restaurants` | When a query/cuisine search finds nothing, it reruns with only the other filters and names concrete alternatives in `notes`, so no client concludes "nothing under ₹150" when only the dish name failed. |

### Group orders (bonus)

A host shares an invite code; friends add dishes from the host's restaurant. A member's portion is added to the
host's `cart_items` (so preview, the confirmation id and place work unchanged) and recorded in `group_items`
with who eats it. At view, preview and place, `_portion_blocks` checks each member's portion against that
member's *current* profile, and the remainder of each line against the host's. With no open group the
remainder is the whole quantity, which is exactly the old owner-only check, so ordinary users (and every
hidden-test user) take the same path as before. A member's change bumps the host's cart version (invalidating
any preview); the host can't replace the cart or cut a dish below members' portions while the group is open;
placing the order closes the group. Group endpoints are REST + UI only: the MCP server keeps its 8 tools.

Friends without an account join through `POST /api/groups/{code}/guest` (name, diet, allergens): a throwaway
account in the host's city, like an eval-token user, created only while the group is open. The group view
returns a bill split (each member's dishes at their prices; the host pays the rest of the cart, or of the placed
order at its snapshot prices; delivery is free) and, once placed, the order's status for members, with the
host's address removed and `cancellable` false: only the host can cancel.

A friend adds dishes by talking to Genie. When the page sends a `group_code` with a chat message and the caller
is a member (not the host) of that open group, Genie gets the group's restaurant in its prompt and one extra
tool, `add_to_group`, which the chat endpoint runs as `groups.set_item` (the same per-person checks as the REST
endpoint). The tool exists only in Genie: the MCP server keeps exactly its 8 tools, and the host's own chat is
unchanged.

### Voice (bonus)

The browser records audio; `/api/voice/transcribe` sends it to Sarvam (`saaras:v4`, `mode=translit`) and the
transcript is sent through `/api/chat` like typed text, so a spoken "yes" meets the same gate. `translit` is
deliberate: Hinglish comes back in Latin script ("haan, order kar do"), which the gate's yes-words expect; a
Devanagari transcript would be refused (safe, but frustrating). A mis-heard request fails the strict yes check
rather than passing it. Replies to spoken turns are rewritten for the ear, then read with Sarvam TTS (`bulbul:v4-flash`). The rewrite
follows the same principle as the order gate: a model may generate, code decides. `voice.speech_script` asks a
Sarvam LLM for a natural rewrite, then accepts it only if (1) every number on screen is still in it
(`numbers_kept`, code) and (2) Sarvam Prism, a decision model that returns a probability rather than text, puts
"faithful to the screen text" at >= 0.9. Otherwise, or on any error or a 4 s timeout, the deterministic
`for_speech` version is spoken. Adds ~0.4 s. Prism alone missed dropped dishes in 3 of 27 cases, which is why the
code check exists ([results](evals/results_speech_check.md)). Without
`SARVAM_API_KEY` the page uses the browser's speech APIs.

### Why the confirmation id lives in code

A prompt saying "always confirm" is a request to the model, not a guarantee. Models skip steps, can be argued
out of them ("I pre-approve everything"), and the hidden tests use *their* agent, not ours. So the server
won't place an order without proof that a preview happened, and that proof is bound to the exact cart:

```mermaid
sequenceDiagram
    participant U as User
    participant G as Genie (or any agent)
    participant S as MCP server
    participant DB as Postgres
    G->>S: preview_order()
    S->>DB: lock cart row, read version v
    S->>DB: insert preview cnf_x (cart_version=v, expires +10 min)
    S-->>G: cnf_x, items, total, ETA, address
    G-->>U: shows preview, asks for "yes"
    U->>G: yes
    Note over G: gate: plain yes? cnf_x from latest preview?<br/>preview shown before this message?
    G->>S: place_order(cnf_x)
    S->>DB: SELECT preview FOR UPDATE (owner? unused? unexpired?)
    S->>DB: SELECT cart FOR UPDATE (version still v?)
    S->>DB: re-check diet/allergens/open, insert order, mark cnf_x used, empty cart
    S-->>G: ORD-…
```

Each failure has its own error code: `CONFIRMATION_INVALID`, `CONFIRMATION_USED`, `CONFIRMATION_EXPIRED`,
`CART_CHANGED`, `HIGH_VALUE_ACK_REQUIRED`. Concurrency: row locks, plus `orders.preview_id UNIQUE` as a
backstop. A test runs three threads placing with the same id: exactly one order is created and two get
`CONFIRMATION_USED`. An optional `idempotency_key` makes retries return the same order; the same key with a
different confirmation id is refused with `IDEMPOTENCY_KEY_REUSED` instead of reporting the old order as new.

### How Genie decides between asking and acting

The rules are in the system prompt (`agent.SYSTEM`); the code enforces the parts that matter for safety.
- **Act by default.** If there's enough to search on, search first rather than asking.
- **Ask exactly one question** only when it can't act at all, e.g. "something nice" with no food hint, or
  "make it two" with nothing in the cart or conversation.
- **Infeasible requests:** when nothing safe matches, search returns `notes` explaining why (for example "18
  dishes hidden: contain soy", or "no Chinese restaurants in Hyderabad"). Genie relays that and offers the
  closest safe alternative.
- **Ordering is never a judgement call:** it always previews and waits, and that part is enforced in code
  (above).

## Data model

```mermaid
erDiagram
    users ||--|| profiles : has
    users ||--o{ addresses : has
    users ||--o{ auth_tokens : has
    users ||--|| carts : has
    carts ||--o{ cart_items : contains
    users ||--o{ group_orders : hosts
    group_orders ||--o{ group_items : "who eats which portion"
    users ||--o{ order_previews : creates
    order_previews ||--o| orders : "becomes (preview_id UNIQUE)"
    orders ||--o{ order_items : contains
    restaurants ||--o{ dishes : serves
    users ||--o{ conversations : has
    conversations ||--o{ messages : contains

    profiles { text diet "CHECK veg|eggetarian|jain|nonveg"
               text[] allergens
               int budget
               text city }
    addresses { uuid id
                bool is_default "partial unique: one default per user"
                float lat
                float lng }
    auth_tokens { bytea token_hash "SHA-256 of the token; raw token never stored"
                  timestamptz expires_at "NULL for eval tokens"
                  timestamptz revoked_at }
    carts { uuid user_id PK
            text restaurant_id "one restaurant per cart"
            int version "bumped on every change" }
    order_previews { text id "cnf_…"
                     int cart_version
                     jsonb items "snapshot"
                     int total
                     bool requires_high_value_ack
                     timestamptz expires_at
                     timestamptz used_at }
    orders { text id "ORD-…"
             text preview_id "UNIQUE"
             text idempotency_key "UNIQUE per user"
             text address_text "snapshot"
             timestamptz placed_at
             timestamptz cancelled_at }
    dishes { text id "D0001 (dataset ids kept)"
             text veg_type "CHECK"
             bool jain_friendly
             int spice_level "CHECK 0-5"
             text[] allergens "CHECK subset of 7 tracked"
             int price }
    restaurants { text id "R001"
                  text description_safe "sanitised"
                  bool injection_flag
                  bool is_open }
    messages { jsonb content "OpenAI-format message"
               text role "CHECK user|assistant|tool" }
```

Notes:
- **Order status is not stored.** It's computed from `placed_at`, `cancelled_at` and `ORDER_STAGE_SECONDS`
  (default 45 s per stage): PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED. This "simulator"
  needs no background worker and survives restarts. Cancelling is allowed while PLACED or ACCEPTED.
- **Previews and orders snapshot items, prices and the address**, so later menu or address edits can't change
  what the user agreed to.
- **ETA** = prep minutes + 5 + haversine distance at 20 km/h, rounded up.
- **Profile allergens accept anything**, e.g. "sesame". Unknown ones are kept, and search warns that the
  catalogue doesn't track them. Dish allergens are limited to the 7 the dataset tracks.

## Trade-offs

| Decision | Why | Cost |
|---|---|---|
| One process for API, MCP, agent and page | One deploy and one URL to keep alive until 31 Jan; no CORS | Can't scale the parts separately (not needed at this size) |
| Stateless MCP (`stateless_http=True`, JSON responses) | Every request carries and re-checks its token; works with any number of workers; plain JSON is easy for any client | No server-to-client notifications (no tool needs them) |
| Genie calls its own `/mcp` over HTTP | Same code path as external agents and the hidden tests | One extra local HTTP hop per tool call (~ms) |
| Hand-written agent loop (~200 lines), no LangGraph | Easy to read, debug and explain; the loop is just "call model → run tools → repeat" | Features like checkpointing would have to be written by hand |
| Confirmation gate in the agent *and* confirmation ids in the server | The server can't see the conversation, and the agent can't be trusted alone | Two places to keep consistent; both are unit-tested |
| Sanitise injected text at seed time | The model never sees the instructions; works for every client, including the judges' agent | A regex filter can miss novel phrasings; the raw description isn't served at all |
| React SPA (Vite), built output committed, served by FastAPI; not Next.js | Same origin as the API (no CORS), the deploy stays Python-only, tool results render as cards (restaurants, preview receipt, order) | A build step for UI changes, and built files in git that must be rebuilt with every UI change |
| Status derived from timestamps | No worker, no cron, restart-safe | Simulated time: an order is "delivered" after ~3 min while the quoted ETA is realistic (24–45 min) |
| `create_all()` instead of migrations | Faster iteration while the schema changed daily | Schema changes need a reset; Alembic is listed as next step |
| `deepseek/deepseek-v4.1-flash-1214` | Fastest (1.3–2.3 s first call) and the only one of 4 DeepSeek models benchmarked that chose correct tool arguments 3/3 times; ~$0.002 per turn | A cheap model: occasional extra tool calls (avg ~5 per request) |
| Neon pooled connection in the same region as Render | Tool calls take ~0.1 s on the server, against ~1 s from India | Cold Neon compute can add a second to the first request |
| Day and part of day (not the minute) in the system prompt | The prompt stays byte-identical for hours, so the provider's prefix cache can reuse the conversation across turns (measured: 13.9k of 14k input tokens cached on a repeat, ~5× cheaper) | Suggestions know "Friday evening", not "19:42" |
| Old tool results shortened in the model's view | Search results were resent on every step: 20k input tokens/turn fell to 13.6k and p95 turn time from 12.6 s to 9.8 s | The model must re-call a tool for details older than the previous turn; the gate still reads the full history |
| OpenRouter routing: fastest provider under a price cap | Uncapped "fastest" sometimes picked a ~35× pricier endpoint (eval cost varied 6×) | Excludes the most expensive endpoints even when they'd be faster |
| Group portions live in the host's cart + `group_items` | Preview/place/confirmation id unchanged; per-person checks added in one function | Two tables to keep consistent; guarded by cart-version bumps and 8 tests |
| Chat limits in memory | No Redis to run; one instance | A restart resets the counters |
| Allergies mentioned only in chat are prompt-enforced | The profile is the source of truth for code checks; the hidden tests and intents set profiles | If a user says "I'm allergic to X" without saving it, only the prompt protects them; Genie says it isn't saved |

## Code map

| File | What it does |
|---|---|
| `app/main.py` | App wiring: routers, `/health`, the page at `/`, MCP mounted at `/mcp` |
| `app/models.py` | Tables and DB constraints |
| `app/schemas.py` | Request validation and normalisation ("Non-Veg"→nonveg, "nuts"→peanut+tree_nut, "Bangalore"→Bengaluru) |
| `app/auth.py` | bcrypt passwords, SHA-256-hashed bearer tokens |
| `app/api_account.py` | Sign up, log in, profile, addresses, `/api/eval/token` |
| `app/guardrails.py` | The single definition of "safe for this user" |
| `app/commerce.py` | Search, menu, cart, preview, place, track, cancel, ETA, status simulator |
| `app/commerce_types.py` | Typed results (also the MCP output schemas) and `CommerceError` |
| `app/mcp_server.py` | The 8 MCP tools, token verification, server instructions |
| `app/agent.py` | Genie loop, system prompt, confirmation gate |
| `app/api_chat.py` | `/api/chat` SSE, conversation storage, cart/order endpoints, order event stream, chat spend limits |
| `app/groups.py`, `app/api_groups.py` | Group orders: create, member items, close, view |
| `app/voice.py`, `app/api_voice.py` | Sarvam speech-to-text / text-to-speech and their endpoints |
| `app/weather.py` | Current weather per city (Open-Meteo) for suggestions |
| `app/sanitize.py` | Injection filter for restaurant descriptions |
| `frontend/src/` | The Genie web app: `App.tsx` (state, chat streaming, tracking), `components/` (chat, tool-result cards, side panel, sign-in), `lib/` (API client, SSE reader, voice) |
| `app/static/` | Built output of `frontend/` (`npm run build`), served at `/` and `/assets` |
| `evals/run_eval.py` | M6 eval harness: dataset / adversarial / holdout sets, `--repeat k` (pass^k), `--foreign MODEL` (generic outside agent) |
| `scripts/seed.py`, `scripts/demo_users.py` | Load the dataset; create the README's test logins |
