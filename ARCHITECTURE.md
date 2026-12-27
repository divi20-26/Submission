# Twiggy Genie Architecture

## Data flow

```text
Next.js discovery/chat UI -> FastAPI catalogue search and commerce API -> SQLite
Official MCP SDK / Streamable HTTP ------------------------------------> commerce API
```

## Components

- `app.py`: FastAPI application, SQLite data seeding, commerce logic, official MCP Python SDK tools and bearer-token authentication
- `1797832421911-twiggy_genie_v1/twiggy_genie_v1`: supplied restaurant, dish and intent data
- `frontend/`: responsive Next.js and Tailwind food discovery, chat, cart and checkout UI
- `eval.py`: 25-intent evaluation runner

## Database tables

The current SQLite schema contains users, carts, cart items, confirmations, orders, order items and tokens.
Restaurants and dishes are also persisted for menu and discovery. PostgreSQL is not configured.

## Security and isolation

Every cart and order operation resolves the bearer token to a user ID.
No user-supplied user ID is accepted for commerce operations.
Cart mutations are constrained to one restaurant.
Dish additions enforce allergen and diet constraints.
Previews create a random confirmation ID, SHA-256 cart snapshot, 10-minute expiry and user ID.
Checkout requires a delivery address. Placing consumes the confirmation and rejects mismatched user, changed cart, expiry and duplicate use.
New account passwords use salted scrypt hashes. Evaluation tokens create isolated temporary users.

## Guardrails

Restaurant and menu text is treated as untrusted data.
The MCP search response omits restaurant descriptions.
Menu descriptions are not used for instruction or address changes.
The backend independently enforces profile allergies, Jain/vegetarian restrictions, budgets and closed restaurants. Explicit diet requests in catalogue search take precedence over a conflicting diet preference; profile allergies and budget remain stricter filters.

## Known gaps

The MCP endpoint uses the official Python SDK's Streamable HTTP transport. Its HTTP requests are protected by the application's existing bearer tokens; OAuth authorization-server discovery is not configured.
There is no LLM-backed conversational agent. The web chat deterministically extracts search filters and calls the catalogue API.
The supplied dataset has no dish image URLs, so cards use illustrative food symbols rather than actual photography.
PostgreSQL is required by the original project specification but is not configured. No public deployment has been verified.

