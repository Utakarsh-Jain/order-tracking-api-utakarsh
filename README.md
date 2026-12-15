# Unified Order Tracking API

A FastAPI-based internal service that provides unified order tracking across multiple courier partners (SwiftKart, BluePost, DashLine), with secure API access, signed webhook ingestion, request tracing/logging, and Docker containerization.

## Project overview

This project (M1â€“M8, M10; M9 automated tests intentionally skipped per faculty instruction) implements:
- Order creation/listing/retrieval/cancellation (in-memory repository)
- Pydantic request/response validation and centralized domain error handling
- API-key protected `/v1` order endpoints
- Async courier tracking fan-out (M6) with timeout handling and partial-result support
- Fake courier simulator + blocking-vs-async demonstration (M7)
- Signed courier webhooks with HMAC verification and background processing (M8)
- Request ID propagation, request logging, process-time headers, readiness endpoint, and Docker support (M10)

## Architecture and folder structure

```text
order-tracking-api-utakarsh/
â”œâ”€â”€ Dockerfile
â”œâ”€â”€ .dockerignore
â”œâ”€â”€ .env.example                  # Example config only (no secrets)
â”œâ”€â”€ pyproject.toml
â”œâ”€â”€ README.md
â”œâ”€â”€ fake_couriers/
â”‚   â””â”€â”€ app.py                    # M7 fake courier FastAPI app (configurable delay/failure)
â””â”€â”€ src/
    â””â”€â”€ tracking_api/
        â”œâ”€â”€ __init__.py
        â”œâ”€â”€ blocking_demo.py      # M7 blocking-trap benchmark/demo (isolated)
        â”œâ”€â”€ config.py             # Environment settings (pydantic-settings)
        â”œâ”€â”€ couriers.py           # M6 async courier fan-out gateway (httpx)
        â”œâ”€â”€ deps.py               # Shared repository, API-key auth, HTTP client deps
        â”œâ”€â”€ errors.py             # Domain exceptions + centralized JSON error handlers
        â”œâ”€â”€ main.py               # FastAPI app, routes, lifespan, readiness
        â”œâ”€â”€ middleware.py         # M10 request ID, process-time header, request logging
        â”œâ”€â”€ models.py             # Pydantic models (orders/tracking/webhooks)
        â”œâ”€â”€ repository.py         # In-memory order + webhook idempotency store
        â””â”€â”€ webhooks.py           # M8 HMAC signature verification + background processing
```

### Runtime design notes
- `FastAPI` app with lifespan-managed shared `httpx.AsyncClient` for courier fan-out.
- In-memory repository (`InMemoryOrderRepository`) is shared via dependency (`deps.py`).
- `/v1/orders*` routes are protected by `X-API-Key` dependency.
- `/v1/webhooks/courier` uses HMAC signature verification (not API key).
- Centralized error handlers return consistent JSON error responses (including `request_id`).

## Python and virtual environment setup

Requirements: Python 3.11+

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

## Dependency installation

```powershell
python -m pip install -e ".[dev]"
```

Main runtime deps: FastAPI, Uvicorn, HTTPX, pydantic-settings.
Dev deps: Black, Ruff, Mypy.

## Environment variable documentation

Copy `.env.example` to `.env` and set real values locally (do not commit `.env`):

```powershell
Copy-Item .env.example .env
```

| Variable | Required | Example / Default | Purpose |
|---|---|---|---|
| `APP_NAME` | No | `Unified Order Tracking API` | App metadata |
| `APP_VERSION` | No | `0.1.0` | App metadata |
| `APP_ENV` | No | `development` | Environment name |
| `API_HOST` | No | `127.0.0.1` | Local bind host |
| `API_PORT` | No | `8000` | Local port |
| `API_KEYS` | Yes (for `/v1` orders) | `["key-123"]` | Allowed API keys for `X-API-Key` auth |
| `COURIER_TIMEOUT_SECONDS` | No | `2.0` | Per-courier timeout for M6 tracking fan-out |
| `WEBHOOK_SECRET` | Yes (for webhooks) | `replace-with-your-webhook-secret` | HMAC secret for webhook signature verification |

Fake courier (M7) env vars (used when running `fake_couriers/app.py`):

| Variable | Default | Purpose |
|---|---:|---|
| `COURIER_NAME` | `swiftkart` | Courier identity (`swiftkart`, `bluepost`, `dashline`) |
| `COURIER_DELAY_SECONDS` | `0` | Artificial response delay (seconds) |
| `COURIER_FAILURE_RATE` | `0` | Failure probability (`0.0` to `1.0`, returns HTTP 503) |

## Run the application (local)

```powershell
uvicorn tracking_api.main:app --reload
```

App URL: `http://127.0.0.1:8000`
Swagger UI: `http://127.0.0.1:8000/docs`

## Implemented API endpoints (request/response examples)

### Health and readiness (public)

#### `GET /health` (liveness)
Response `200`:
```json
{
  "status": "ok",
  "version": "0.1.0"
}
```

#### `GET /ready` (readiness)
Checks required runtime resources (shared HTTP client initialized/not closed, repository usable).

Ready response `200`:
```json
{
  "status": "ready",
  "checks": {
    "http_client": "ok",
    "repository": "ok"
  }
}
```

Not ready response `503`:
```json
{
  "status": "not_ready",
  "checks": {
    "http_client": "unavailable",
    "repository": "ok"
  }
}
```

### Orders (require `X-API-Key`)

#### `POST /v1/orders` (create order)
Request:
```json
{
  "customer_name": "Utakarsh Jain",
  "phone": "9876543210",
  "address": { "line1": "123 Main Street", "city": "Indore", "pincode": "452001" },
  "items": [{ "sku": "SKU1", "qty": 2, "unit_price": "10.00" }],
  "payment_mode": "PREPAID"
}
```

Response `201` (also sets `Location: /v1/orders/ORD-1001`):
```json
{
  "order_id": "ORD-1001",
  "status": "CREATED",
  "total": "20.00"
}
```

#### `GET /v1/orders/{order_id}`
Response `200`:
```json
{
  "order_id": "ORD-1001",
  "customer_name": "Utakarsh Jain",
  "phone": "9876543210",
  "address": { "line1": "123 Main Street", "city": "Indore", "pincode": "452001" },
  "items": [{ "sku": "SKU1", "qty": 2, "unit_price": "10.00" }],
  "payment_mode": "PREPAID",
  "cod_amount": null,
  "status": "CREATED",
  "total": "20.00"
}
```

#### `GET /v1/orders?status=CREATED&limit=10&offset=0`
Response `200` (includes `X-Total-Count` header):
```json
[
  {
    "order_id": "ORD-1001",
    "status": "CREATED",
    "total": "20.00"
  }
]
```

#### `DELETE /v1/orders/{order_id}` (cancel)
Response `204` with empty body.
If shipment is in transit, returns `409` with centralized error JSON.

#### `GET /v1/orders/{order_id}/tracking` (M6 async fan-out)
Calls SwiftKart/BluePost/DashLine concurrently (async `httpx`) and returns combined results.
Response header includes `X-Partial-Result: true|false`.

Response `200` (all succeeded):
```json
{
  "order_id": "ORD-1001",
  "results": [
    {"courier": "swiftkart", "status": "in_transit", "last_update": "2026-01-01T00:00:00+00:00"},
    {"courier": "bluepost", "status": "in_transit", "last_update": "2026-01-01T00:00:00+00:00"},
    {"courier": "dashline", "status": "in_transit", "last_update": "2026-01-01T00:00:00+00:00"}
  ],
  "errors": [],
  "partial": false
}
```

Partial failure example (`X-Partial-Result: true`):
```json
{
  "order_id": "ORD-1001",
  "results": [
    {"courier": "swiftkart", "status": "in_transit", "last_update": "2026-01-01T00:00:00+00:00"}
  ],
  "errors": [
    {"courier": "bluepost", "reason": "timeout after 2.0s"}
  ],
  "partial": true
}
```

### Signed webhook (HMAC verified, background processed)

#### `POST /v1/webhooks/courier`
Headers:
- `Content-Type: application/json`
- `X-Signature: sha256=<hex hmac sha256 of exact raw body>`

Request body:
```json
{
  "event_id": "evt-123",
  "awb": "ORD-1001",
  "status": "IN_TRANSIT",
  "occurred_at": "2026-01-01T00:00:00Z"
}
```

Responses:
- `202 {"accepted": true}` for a valid new event
- `202 {"accepted": true, "duplicate": true}` for a valid duplicate `event_id`
- `401` for missing/invalid signature
- `422` for invalid payload / unsupported status

## API key authentication instructions

- Protected routes: `/v1/orders*` (all routes under the `/v1` router)
- Send header: `X-API-Key: <your-key>`
- Keys are configured via `API_KEYS` env var (JSON list), e.g. `API_KEYS=["key-123"]`
- Missing/invalid key returns `401` with centralized error JSON.
- Do not hardcode real keys in code or commits; use `.env` locally / runtime env vars in Docker.

Example:
```bash
curl -H "X-API-Key: key-123" http://127.0.0.1:8000/v1/orders
```

## Courier tracking and partial-result behavior (M6)

- Tracking endpoint: `GET /v1/orders/{order_id}/tracking`
- The API validates the order exists, then fans out concurrently to all configured couriers using a shared async `httpx.AsyncClient`.
- Per-courier timeout is controlled by `COURIER_TIMEOUT_SECONDS`.
- Results and errors are aggregated per courier.
- `partial` is `true` when one or more couriers fail/time out; successful courier results are still returned.
- Response header `X-Partial-Result` mirrors the `partial` flag (`true`/`false`).

## Signed webhook usage and signature generation instructions

1. Set `WEBHOOK_SECRET` in environment/.env.
2. Compute HMAC-SHA256 over the **exact raw request body bytes** using `WEBHOOK_SECRET`.
3. Send header `X-Signature: sha256=<hex digest>`.
4. Server verifies signature before parsing/trusting payload.

PowerShell signature example:
```powershell
$secret = "replace-with-your-webhook-secret"
$body = '{"event_id":"evt-123","awb":"ORD-1001","status":"IN_TRANSIT","occurred_at":"2026-01-01T00:00:00Z"}'
$bytes = [System.Text.Encoding]::UTF8.GetBytes($body)
$hmac = New-Object System.Security.Cryptography.HMACSHA256 ([System.Text.Encoding]::UTF8.GetBytes($secret))
$hash = ($hmac.ComputeHash($bytes) | ForEach-Object { $_.ToString("x2") }) -join ""
"sha256=$hash"
```

Python signature example:
```python
import hashlib, hmac
secret = b"replace-with-your-webhook-secret"
body = b'{"event_id":"evt-123","awb":"ORD-1001","status":"IN_TRANSIT","occurred_at":"2026-01-01T00:00:00Z"}'
print("sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest())
```

Notes:
- Duplicate `event_id` is accepted but not processed twice (idempotent).
- Unknown AWB/order is handled safely in background processing (no crash).
- Webhook secret is never logged or exposed.

## Running fake courier servers (M7)

Start each courier in a separate terminal (PowerShell):

```powershell
# SwiftKart (8001)
$env:COURIER_NAME="swiftkart"
$env:COURIER_DELAY_SECONDS="0.5"
$env:COURIER_FAILURE_RATE="0.0"
.\.venv\Scripts\python.exe -m uvicorn fake_couriers.app:app --host 127.0.0.1 --port 8001
```

```powershell
# BluePost (8002)
$env:COURIER_NAME="bluepost"
$env:COURIER_DELAY_SECONDS="0.5"
$env:COURIER_FAILURE_RATE="0.0"
.\.venv\Scripts\python.exe -m uvicorn fake_couriers.app:app --host 127.0.0.1 --port 8002
```

```powershell
# DashLine (8003)
$env:COURIER_NAME="dashline"
$env:COURIER_DELAY_SECONDS="0.5"
$env:COURIER_FAILURE_RATE="0.0"
.\.venv\Scripts\python.exe -m uvicorn fake_couriers.app:app --host 127.0.0.1 --port 8003
```

To simulate failures (HTTP 503), set `COURIER_FAILURE_RATE` (e.g. `0.2`).

## Actual M6 async performance measurements

No separate numeric M6 benchmark artifact was recorded in the repository history. The actual M6 implementation evidence is:
- `src/tracking_api/couriers.py` uses async `httpx.AsyncClient` + `asyncio.gather(..., return_exceptions=True)` for concurrent courier fan-out.
- Per-courier timeout is enforced (`COURIER_TIMEOUT_SECONDS`, default 2.0s).
- Partial failures are returned without failing the whole response (`partial` + `errors` + `X-Partial-Result`).

For measured latency behavior under concurrent load, use the M7 benchmark results below (which compare blocking vs thread offload vs the same native async approach used in production).

## Actual M7 blocking vs asyncio.to_thread vs httpx.AsyncClient comparison

Measured locally on Windows with 3 fake couriers (`COURIER_DELAY_SECONDS=0.5`, `COURIER_FAILURE_RATE=0`), 20 concurrent tracking requests:

| Approach | Total (s) | /health p95 (ms) | /health avg (ms) | /health max (ms) | Samples | Success | Failures |
|---|---:|---:|---:|---:|---:|---:|---:|
| A. Direct sync client in async route (blocking) | 115.695 | 60818.738 | 54030.195 | 61573.020 | 2 | 8 | 12 |
| B. Sync client via `asyncio.to_thread()` | 15.797 | 12.864 | 73.490 | 8062.152 | 123 | 20 | 0 |
| C. Native async `httpx.AsyncClient` | 9.223 | 2898.023 | 608.402 | 8012.996 | 14 | 20 | 0 |

Command used:
```powershell
.\.venv\Scripts\python.exe -m tracking_api.blocking_demo --mode all --count 20 --port 8011
```

## Request ID middleware behavior (M10)

Implemented in `src/tracking_api/middleware.py` and wired in `src/tracking_api/main.py`.

- Reads incoming `X-Request-ID` header.
- If present and valid, preserves it; if missing/invalid/too long, generates a new ID (`req-<uuid>`).
- Stores request ID in a `contextvars.ContextVar` (available to logging) and on `request.state.request_id`.
- Adds `X-Request-ID` to every HTTP response (success and error responses handled by the app).
- Resets the context variable in a `finally` block after request completion (including exceptions).
- Uses per-request context (safe for concurrent requests).
- Invalid/unsafe IDs are rejected by a conservative character/length check.

## Logging format and examples (M10)

Request logging is configured in `src/tracking_api/middleware.py` using Python standard logging.

Each request log line includes:
- timestamp
- log level
- request ID
- HTTP method
- request path
- status code
- processing duration in milliseconds

Format:
```text
YYYY-MM-DD HH:MM:SS LEVEL <request_id> <METHOD> <PATH> <STATUS> <DURATIONms>
```

Examples:
```text
2026-12-15 09:03:47 INFO req-5f36a1a364cc GET /health 200 2ms
2026-12-15 09:03:47 INFO my-req-1 GET /health 200 0ms
2026-12-15 09:03:47 INFO req-ed98a0b38e7d GET /v1/orders/ORD-9999 404 6ms
2026-12-15 09:03:47 INFO req-96e2e369bd78 POST /v1/webhooks/courier 401 1ms
```

Sensitive values (API keys, webhook secret, auth headers, personal payload data) are not logged by the middleware.

## X-Process-Time-ms header (M10)

- Middleware measures actual request processing time using `time.perf_counter()`.
- Adds `X-Process-Time-ms` to every HTTP response.
- Value is milliseconds (float formatted, e.g. `1.55`).

## /health and /ready endpoints

- `GET /health` = **liveness**: simple process is up/responding check (kept unchanged).
- `GET /ready` = **readiness**: checks required app resources are available before serving traffic.
  - verifies shared async HTTP client exists on app state and is not closed
  - verifies repository dependency is usable via a lightweight call
  - returns `200` when ready, `503` when not ready

## Docker build, run, and manual verification commands

### Build

```powershell
docker build -t order-tracking-api .
```

### Run (pass env vars at runtime)

```powershell
docker run -p 8000:8000 --env-file .env order-tracking-api
```

Notes:
- Container runs as a non-root user.
- `.env` is not copied into the image (`.dockerignore` excludes it).
- App listens on port `8000` via Uvicorn.

### Manual Docker verification (PowerShell/curl)

```powershell
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/ready
curl -H "X-API-Key: <your-key>" http://127.0.0.1:8000/v1/orders
```

## Manual verification steps (Postman/curl)

### 1) Request ID + process time headers
- Send `GET /health` without `X-Request-ID` -> response should include generated `X-Request-ID` and `X-Process-Time-ms`.
- Send `GET /health` with `X-Request-ID: my-trace-123` -> response should echo `X-Request-ID: my-trace-123`.

### 2) Readiness
- `GET /ready` should return `200` with `"status":"ready"` when app started normally.
- `/health` should still return `200` liveness payload.

### 3) Auth + orders
- `POST /v1/orders` without/invalid `X-API-Key` -> `401`.
- `POST /v1/orders` with valid key -> `201`.
- `GET /v1/orders/{id}` with valid key -> `200`.
- `GET /v1/orders/{missing}` -> `404` with error JSON containing `request_id`.

### 4) Tracking (M6) with fake couriers
- Start 3 fake couriers on ports 8001-8003.
- Create an order, then `GET /v1/orders/{id}/tracking`.
- Confirm `X-Partial-Result` header and combined `results/errors/partial` body.

### 5) Signed webhook (M8)
- Set `WEBHOOK_SECRET`.
- POST valid signed webhook to `/v1/webhooks/courier` -> `202 {"accepted":true}`.
- Repeat same `event_id` -> `202 {"accepted":true,"duplicate":true}`.
- Bad/missing signature -> `401`.
- Invalid status/payload -> `422`.

## Code quality

```powershell
black .
ruff check .
mypy src
git diff --check
```

## Notes / limitations

- Repository is in-memory (orders and processed webhook event IDs reset on restart).
- No automated tests were added (M9 intentionally skipped by instruction).
- Docker/manual Postman verification commands are documented above; this environment did not execute Docker or Postman GUI verification as part of this change.
