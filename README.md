# Unified Order Tracking API

A FastAPI-based internal service designed to provide unified order tracking across multiple courier partners.

## Project Overview

This project integrates multiple courier services into a single API, allowing an internal marketplace to manage orders and retrieve unified tracking information.

## Technology Stack

- Python 3.11
- FastAPI
- Uvicorn
- Pydantic / pydantic-settings
- HTTPX (async production HTTP client)
- Requests (used by Project 1 sync client)
- Ruff
- Black
- Mypy

## Project Structure

```text
order-tracking-api-utakarsh/
├── fake_couriers/
│   └── app.py                  # M7 fake courier server (FastAPI)
├── src/
│   └── tracking_api/
│       ├── __init__.py
│       ├── blocking_demo.py    # M7 blocking-trap benchmark/demo (isolated)
│       ├── config.py
│       ├── couriers.py         # M6 async courier fan-out gateway
│       ├── deps.py
│       ├── errors.py
│       ├── main.py
│       ├── models.py
│       └── repository.py
├── .env.example
├── pyproject.toml
└── README.md
```

## Setup Instructions

### 1. Clone the repository

```bash
git clone <repository-url>
cd order-tracking-api-utakarsh
```

### 2. Create and activate virtual environment

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
python -m pip install -e ".[dev]"
```

### 4. Configure environment

Copy `.env.example` to `.env` and set values as needed (do not commit `.env`).

```powershell
Copy-Item .env.example .env
```

## Run the Application

```bash
uvicorn tracking_api.main:app --reload
```

The application runs at:

- http://127.0.0.1:8000

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Check API health (public) |
| POST | `/v1/orders` | Create an order (API key required) |
| GET | `/v1/orders` | List orders (API key required) |
| GET | `/v1/orders/{order_id}` | Get order details (API key required) |
| DELETE | `/v1/orders/{order_id}` | Cancel an order (API key required) |
| GET | `/v1/orders/{order_id}/tracking` | Fan out tracking to all couriers (API key required) |

### M8 Webhook Endpoint

| Method | Endpoint | Description |
|---|---|---|
| POST | `/v1/webhooks/courier` | Accept a signed courier webhook (HMAC verified, background processed) |


## API Documentation

- Swagger UI: http://127.0.0.1:8000/docs
- OpenAPI Schema: http://127.0.0.1:8000/openapi.json

## M8: Signed Webhooks and Background Processing

### Webhook endpoint

- **Endpoint:** `POST /v1/webhooks/courier`
- **Auth:** HMAC signature (not API key). The endpoint verifies `X-Signature` against the raw request body.
- **Content-Type:** `application/json`

#### Request format

```json
{
  "event_id": "evt-123",
  "awb": "ORD-1001",
  "status": "IN_TRANSIT",
  "occurred_at": "2026-01-01T00:00:00Z"
}
```

Fields:
- `event_id` (string, required): unique webhook event ID (used for idempotency).
- `awb` (string, required): shipment/order identifier (matches the order ID/AWB).
- `status` (string, required): one of `CREATED`, `CANCELLED`, `SHIPPED`, `IN_TRANSIT`, `DELIVERED`.
- `occurred_at` (string, required): event timestamp from the courier.

### Configure `WEBHOOK_SECRET`

Set `WEBHOOK_SECRET` in `.env` (or environment). Do not commit `.env`.

```env
WEBHOOK_SECRET=replace-with-your-webhook-secret
```

The server reads it via existing settings (`src/tracking_api/config.py`).

### HMAC-SHA256 signature (how to generate)

Signature header format:

```text
X-Signature: sha256=<hexadecimal HMAC-SHA256 digest>
```

The digest is computed over the **exact raw request body bytes** using `WEBHOOK_SECRET`.

PowerShell example (generate signature for a JSON file/body):

```powershell
$secret = "replace-with-your-webhook-secret"
$body = '{"event_id":"evt-123","awb":"ORD-1001","status":"IN_TRANSIT","occurred_at":"2026-01-01T00:00:00Z"}'
$bytes = [System.Text.Encoding]::UTF8.GetBytes($body)
$hmac = New-Object System.Security.Cryptography.HMACSHA256 ([System.Text.Encoding]::UTF8.GetBytes($secret))
$hash = ($hmac.ComputeHash($bytes) | ForEach-Object { $_.ToString("x2") }) -join ""
$sig = "sha256=$hash"
$sig
```

Python example:

```python
import hashlib, hmac
secret = b"replace-with-your-webhook-secret"
body = b'{"event_id":"evt-123","awb":"ORD-1001","status":"IN_TRANSIT","occurred_at":"2026-01-01T00:00:00Z"}'
print("sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest())
```

### Valid / invalid signature examples

Valid request (PowerShell):

```powershell
$secret = "replace-with-your-webhook-secret"
$body = '{"event_id":"evt-123","awb":"ORD-1001","status":"IN_TRANSIT","occurred_at":"2026-01-01T00:00:00Z"}'
$bytes = [System.Text.Encoding]::UTF8.GetBytes($body)
$hmac = New-Object System.Security.Cryptography.HMACSHA256 ([System.Text.Encoding]::UTF8.GetBytes($secret))
$hash = ($hmac.ComputeHash($bytes) | ForEach-Object { $_.ToString("x2") }) -join ""
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/v1/webhooks/courier" `
  -ContentType "application/json" `
  -Headers @{ "X-Signature" = "sha256=$hash" } `
  -Body $body
```

Expected response (HTTP 202):

```json
{"accepted": true}
```

Invalid signature example (HTTP 401):

```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/v1/webhooks/courier" `
  -ContentType "application/json" `
  -Headers @{ "X-Signature" = "sha256=bad" } `
  -Body $body
```

Missing signature also returns HTTP 401. Invalid/unsupported status or malformed payload returns HTTP 422 (existing centralized error contract).

### Duplicate event handling

- Duplicate `event_id` values are detected using an in-memory processed-event set in the repository.
- A duplicate valid webhook returns **HTTP 202** with:

```json
{"accepted": true, "duplicate": true}
```

- The event is **not processed twice** (idempotent).

### Background processing behavior

- Signature is verified against the **raw request body** before trusting/processing the payload.
- After a valid signature and payload validation, the API returns **HTTP 202 immediately**.
- The status update runs in a FastAPI `BackgroundTasks` handler.
- Background processing updates the matching order status (by AWB/order ID) using the existing repository/domain logic.
- Unknown orders are handled safely (logged, no crash). The webhook secret is never exposed or logged.

### Manual verification steps

1. Start the API (`uvicorn tracking_api.main:app --reload`) with `WEBHOOK_SECRET` set.
2. Create an order (`POST /v1/orders` with `X-API-Key`) and note `order_id` (used as AWB).
3. Send a signed webhook for that `awb` with status `IN_TRANSIT`.
4. Confirm response is `202 {"accepted": true}`.
5. `GET /v1/orders/{order_id}` and confirm status changed to `IN_TRANSIT`.
6. Re-send the same `event_id` with the same valid signature; confirm `202 {"accepted": true, "duplicate": true}` and status does not regress.
7. Send with bad/missing `X-Signature`; confirm `401`.
8. Send with unsupported status (e.g. `LOST`); confirm `422`.

## M7: Fake Courier Server and the Blocking Trap

### Fake courier setup

The fake courier server simulates the three courier partners used by M6:
- SwiftKart (`http://localhost:8001`)
- BluePost (`http://localhost:8002`)
- DashLine (`http://localhost:8003`)

It returns tracking responses compatible with the existing M6 `CourierGateway` (`GET /tracking/{order_id}`) and can simulate delays and HTTP 503 failures. No real external courier APIs are called.

### Environment variables (fake courier)

| Variable | Default | Description |
|---|---:|---|
| `COURIER_NAME` | `swiftkart` | Courier name returned by the fake server (`swiftkart`, `bluepost`, `dashline`) |
| `COURIER_DELAY_SECONDS` | `0` | Artificial delay (seconds) before responding |
| `COURIER_FAILURE_RATE` | `0` | Failure probability from `0.0` to `1.0` (returns HTTP 503) |

### Run the three fake courier instances (separate ports)

Start each courier in its own terminal (PowerShell examples):

```powershell
# Terminal 1 - SwiftKart
$env:COURIER_NAME="swiftkart"
$env:COURIER_DELAY_SECONDS="0.5"
$env:COURIER_FAILURE_RATE="0.0"
.\.venv\Scripts\python.exe -m uvicorn fake_couriers.app:app --host 127.0.0.1 --port 8001
```

```powershell
# Terminal 2 - BluePost
$env:COURIER_NAME="bluepost"
$env:COURIER_DELAY_SECONDS="0.5"
$env:COURIER_FAILURE_RATE="0.0"
.\.venv\Scripts\python.exe -m uvicorn fake_couriers.app:app --host 127.0.0.1 --port 8002
```

```powershell
# Terminal 3 - DashLine
$env:COURIER_NAME="dashline"
$env:COURIER_DELAY_SECONDS="0.5"
$env:COURIER_FAILURE_RATE="0.0"
.\.venv\Scripts\python.exe -m uvicorn fake_couriers.app:app --host 127.0.0.1 --port 8003
```

To simulate failures (example: ~20% HTTP 503 responses), set:

```powershell
$env:COURIER_FAILURE_RATE="0.2"
```

### Run the blocking comparison

The demo is isolated in `src/tracking_api/blocking_demo.py` and does not change the production M6 tracking implementation.
It reuses the existing synchronous `FastShipClient` from Project 1 (`courier-client-utakarsh`) to demonstrate blocking I/O, and compares:

- **A.** Direct synchronous Project 1 client call inside an `async def` route (blocking)
- **B.** Synchronous call offloaded with `asyncio.to_thread()`
- **C.** Native asynchronous `httpx.AsyncClient` (production approach)

With the 3 fake couriers running, run:

```powershell
.\.venv\Scripts\python.exe -m tracking_api.blocking_demo --mode all --count 20 --port 8011
```

The script starts a temporary demo server per approach, runs 20 concurrent tracking requests, and measures `/health` latency (from outside the server) while tracking requests are running.

### Actual benchmark measurements

Measured locally on Windows with 3 fake couriers (`COURIER_DELAY_SECONDS=0.5`, `COURIER_FAILURE_RATE=0`), 20 concurrent tracking requests:

| Approach | Total (s) | /health p95 (ms) | /health avg (ms) | /health max (ms) | Samples | Success | Failures |
|---|---:|---:|---:|---:|---:|---:|---:|
| A. Direct sync client in async route (blocking) | 115.695 | 60818.738 | 54030.195 | 61573.020 | 2 | 8 | 12 |
| B. Sync client via `asyncio.to_thread()` | 15.797 | 12.864 | 73.490 | 8062.152 | 123 | 20 | 0 |
| C. Native async `httpx.AsyncClient` | 9.223 | 2898.023 | 608.402 | 8012.996 | 14 | 20 | 0 |

### Why blocking calls hurt event-loop responsiveness

FastAPI/uvicorn runs `async def` route handlers on the event loop. The synchronous Project 1 client uses `requests`, which blocks the thread while waiting for network I/O. When that blocking call is made directly inside an `async def` route (Approach A), the event loop cannot service other requests (including `/health`) until the blocking work finishes. This causes extreme latency spikes and timeouts.

`asyncio.to_thread()` (Approach B) moves the blocking work to a worker thread so the event loop stays responsive. The native async `httpx.AsyncClient` approach (Approach C) is the production choice for M6 because it performs non-blocking I/O on the event loop and composes cleanly with `asyncio.gather` fan-out.

## Current Milestone

### M8 - Signed Webhooks and Background Processing

- Added `WebhookEvent` Pydantic model with status validation against supported order statuses.
- Added HMAC-SHA256 webhook signature verification (`X-Signature: sha256=<hex>`) over the exact raw request body with constant-time comparison.
- Added `POST /v1/webhooks/courier` to accept valid signed events (202), reject invalid/missing signatures (401), and reject invalid payloads (422).
- Processed webhook status updates via FastAPI `BackgroundTasks` with in-memory event-id idempotency and safe handling for unknown orders.

### M7 - Fake Courier Server and the Blocking Trap

- Added configurable fake courier FastAPI server (`fake_couriers/app.py`) for SwiftKart, BluePost, and DashLine.
- Added isolated blocking-vs-async demo comparing direct sync, `asyncio.to_thread()`, and native async HTTPX.
- Recorded actual `/health` p95 latency measurements under concurrent tracking load.
- Kept production M6 tracking implementation on native async HTTPX.

## Code Quality

```bash
black .
ruff check .
mypy src
```
