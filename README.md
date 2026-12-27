# Twiggy Genie

Twiggy Genie is an end-to-end conversational food ordering system built from the supplied dataset.

## Features

- 120 restaurants and 3,000 dishes seeded from the supplied JSON
- FastAPI commerce REST API
- SQLite storage for the current implementation; PostgreSQL is not configured
- Bearer-token authentication and per-user carts/orders
- Catalogue-backed natural-language dish search with city, cuisine, diet, allergen, price and spice filters
- Mobile-first Next.js food discovery, conversational results, cart controls, profile preferences and checkout approval
- Official MCP Python SDK server at `/mcp` using Streamable HTTP and typed tool schemas
- MCP tools:
  `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`,
  `place_order`, `get_order`, `track_order`, and `cancel_order`
- 10-minute, user-bound, cart-hash confirmation IDs
- Backend allergy, diet, closed-restaurant, budget, delivery-address and confirmation validation
- 25-scenario evaluation script

The supplied catalogue has no dish image URLs. The UI uses small illustrative
food symbols rather than presenting unrelated stock photography as actual menu images.

## Run locally

### Backend

```powershell
cd "C:\Users\user\Desktop\Acrio Job"
python -m pip install -r requirements.txt
python -m uvicorn app:app --host 0.0.0.0 --port 8000
```

Open `http://127.0.0.1:8000/docs`.

### Evaluation token

```text
GET /api/eval/token
POST /api/eval/token
```

Request a new isolated evaluation token; it expires after 24 hours:

```text
Authorization: Bearer <token returned by /api/eval/token>
```

Use the `token` value returned by `/api/eval/token` as the bearer token.

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

For `npm run dev`, the frontend defaults to `http://127.0.0.1:8000`.
For production, set `NEXT_PUBLIC_API_URL` **before** `npm run build` (Next.js
inlines `NEXT_PUBLIC_*` variables into the browser bundle). The production
frontend intentionally does not fall back to a user's own `127.0.0.1`.

## MCP

The official `mcp` Python SDK exposes the tools at `/mcp` over Streamable HTTP.
Each request requires the application's bearer token; create a local evaluation
token with `/api/eval/token`. The SDK generates input and output schemas from
the tool type annotations.

```powershell
python -m pytest -q tests/test_mcp_sdk.py
```

The MCP integration tests use the official SDK `Client` over HTTP to verify
initialization, tool discovery, schemas, authentication, per-user isolation and
the full order lifecycle. The bearer tokens are application tokens; OAuth
authorization-server discovery is not configured.

## Evaluation

With the backend running:

```powershell
python eval.py
```

The script performs a heuristic menu-filtering screen on the first 25 intents. It does not run a conversational agent or complete end-to-end cart/checkout scenarios, so its success metric is not a validated task-success score.

The latest local heuristic run (not an end-to-end evaluation) produced:

```json
{
  "scenarios": 25,
  "successes": 21,
  "task_success_rate": 0.84,
  "constraint_violations": 4,
  "average_tool_calls": 2.16,
  "average_latency_seconds": 0.039,
  "estimated_api_cost_usd": 0.0
}
```

## API highlights

- `GET /api/restaurants`
- `GET /api/restaurants/{id}`
- `GET /api/restaurants/{id}/menu`
- `GET /api/search/dishes?q=...`
- `GET /api/cart`
- `POST /api/cart/items`
- `PATCH /api/cart/items/{dish_id}`
- `DELETE /api/cart/items/{dish_id}`
- `POST /api/orders/preview`
- `POST /api/orders/place`
- `GET /api/orders/{order_id}`
- `GET /api/orders/{order_id}/track`
- `POST /api/orders/{order_id}/cancel`

Checkout requires a delivery address in the user's profile. Profile preferences
can be edited from the avatar/profile panel in the web app.

## Environment

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_PATH` | `twiggy.db` | SQLite database file |
| `PORT` | `8000` | HTTP server port |
| `NEXT_PUBLIC_API_URL` | `http://127.0.0.1:8000` | Frontend API URL |
| `CORS_ALLOWED_ORIGINS` | local frontend origins | Comma-separated allowed browser origins; set the deployed frontend origin in production |
| `MCP_ALLOWED_HOSTS` | localhost-only SDK defaults | Comma-separated MCP Host allowlist; for a deployed host include both `mcp.example.com` and `mcp.example.com:*` |
| `MCP_ALLOWED_ORIGINS` | localhost-only SDK defaults | Comma-separated MCP Origin allowlist for browser-based clients |

## Deployment

The frontend is deployed on Vercel at
https://twiggy-genie-web-preview.vercel.app. The public page was verified to
load, but this is currently a frontend-only deployment: `NEXT_PUBLIC_API_URL`
is not configured, so API-backed search, cart and checkout are unavailable.
The FastAPI backend is not publicly deployed.

The included `Dockerfile` and `Procfile` support container and PaaS deployment.
The backend currently uses SQLite; PostgreSQL has not been configured or
verified. The evaluation-token endpoint creates a separate temporary user for
each token; it is intended for evaluation, not production identity management.

## Tests

```powershell
python -m pip install -r dev-requirements.txt
python -m pytest -q
cd frontend
npm install
npm run build
```

