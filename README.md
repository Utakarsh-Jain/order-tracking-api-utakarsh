# Unified Order Tracking API

A FastAPI-based service that provides unified order tracking across multiple courier partners — SwiftKart, BluePost, and DashLine.

The service supports order management, asynchronous courier tracking, API-key authentication, HMAC-signed webhook ingestion, request tracing, structured request logging, and Docker deployment.

## 1. Project Overview

This project implements milestones M1–M8 and M10. M9 automated tests were intentionally skipped as instructed.

### Implemented Features

- Create, retrieve, list, and cancel orders.
- Pydantic-based request and response validation.
- Centralized exception handling with consistent JSON responses.
- API-key authentication for order endpoints.
- Asynchronous tracking requests to multiple courier partners.
- Per-courier timeout handling and partial-result responses.
- Fake courier simulator for testing asynchronous behavior.
- Blocking vs. asynchronous execution demonstration.
- HMAC-SHA256 signature verification for courier webhooks.
- Background processing and duplicate-event protection.
- Request ID propagation and request logging.
- Request processing-time response headers.
- Health and readiness endpoints.
- Docker image configuration and non-root container execution.

## 2. Architecture and Folder Structure

```text
order-tracking-api-utakarsh/
├── Dockerfile
├── .dockerignore
├── .env.example
├── pyproject.toml
├── README.md
├── fake_couriers/
│   └── app.py
└── src/
    └── tracking_api/
        ├── __init__.py
        ├── blocking_demo.py
        ├── config.py
        ├── couriers.py
        ├── deps.py
        ├── errors.py
        ├── main.py
        ├── middleware.py
        ├── models.py
        ├── repository.py
        └── webhooks.py
```

### Module Responsibilities

| File | Responsibility |
|---|---|
| `main.py` | FastAPI application, routes, lifespan management, and readiness endpoint. |
| `config.py` | Environment-based configuration using Pydantic Settings. |
| `models.py` | Pydantic request and response models. |
| `repository.py` | In-memory order storage and webhook event tracking. |
| `deps.py` | Shared dependencies, API-key authentication, and HTTP client access. |
| `couriers.py` | Asynchronous requests to multiple courier providers. |
| `errors.py` | Domain exceptions and centralized exception handlers. |
| `webhooks.py` | HMAC signature verification and webhook event processing. |
| `middleware.py` | Request ID propagation, request logging, and processing-time headers. |
| `blocking_demo.py` | Demonstration and benchmark of blocking, thread-offloaded, and native async approaches. |
| `fake_couriers/app.py` | Simulated courier API with configurable delays and failures. |

### Runtime Architecture

1. A client sends an HTTP request to the FastAPI application.
2. Middleware establishes a request ID and measures processing time.
3. Protected order routes validate the `X-API-Key` header.
4. Route handlers use the shared repository to manage orders.
5. Tracking requests call courier providers concurrently through `httpx.AsyncClient`.
6. Webhook requests are authenticated separately using HMAC-SHA256.
7. Centralized exception handlers return consistent error responses.

**Authentication distinction:**
- `/v1/orders` routes use API-key authentication.
- `/v1/webhooks/courier` uses HMAC signature verification.
- `/health` and `/ready` are public endpoints.

## 3. Requirements and Setup

Requirements:
- Python 3.11+
- pip
- Docker (for container execution)

### Create a virtual environment

PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### Install dependencies

```powershell
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Main dependencies:
- FastAPI
- Uvicorn
- HTTPX
- Pydantic
- pydantic-settings

Development dependencies:
- Black
- Ruff
- Mypy

## 4. Environment Configuration

Copy the example environment file:

```powershell
Copy-Item .env.example .env
```

Configure the following variables:

| Variable | Required | Example / Default | Purpose |
|---|---|---|---|
| `API_KEYS` | Yes, for protected order routes | `["key-123"]` | Allowed API keys for `X-API-Key` authentication. |
| `COURIER_TIMEOUT_SECONDS` | No | `2.0` | Timeout for each courier tracking request. |
| `WEBHOOK_SECRET` | Yes, for valid webhook authentication | `replace-with-your-secret` | Secret used to calculate and verify HMAC signatures. |

`API_KEYS` must be supplied as a JSON list.

Example `.env`:

```env
API_KEYS=["key-123"]
COURIER_TIMEOUT_SECONDS=2.0
WEBHOOK_SECRET=replace-with-your-secret
```

Do not commit `.env` or expose real API keys and webhook secrets.

### Fake Courier Configuration

The fake courier simulator supports these environment variables:

| Variable | Default | Purpose |
|---|---:|---|
| `COURIER_NAME` | `swiftkart` | Courier identity. |
| `COURIER_DELAY_SECONDS` | `0` | Artificial response delay. |
| `COURIER_FAILURE_RATE` | `0` | Probability of returning HTTP 503. |

`COURIER_FAILURE_RATE` accepts values between `0.0` and `1.0`.

## 5. Running the Application

Start the main API:

```powershell
uvicorn tracking_api.main:app --reload
```

Application URL:

```text
http://127.0.0.1:8000
```

Swagger documentation:

```text
http://127.0.0.1:8000/docs
```

## 6. API Endpoints

### Health and Readiness

These endpoints are public.

#### GET `/health`

Checks whether the application is running.

Example response:

```json
{
  "status": "ok",
  "version": "0.1.0"
}
```

#### GET `/ready`

Checks whether the application is ready to serve requests.

Successful response:

```json
{
  "status": "ready",
  "checks": {
    "http_client": "ok",
    "repository": "ok"
  }
}
```

If a required resource is unavailable, the endpoint returns HTTP 503:

```json
{
  "status": "not_ready",
  "checks": {
    "http_client": "unavailable",
    "repository": "ok"
  }
}
```

### Order Endpoints

All endpoints below require:

```http
X-API-Key: key-123
```

#### POST `/v1/orders`

Creates a new order.

Example request:

```json
{
  "customer_name": "Test Customer",
  "phone": "9000000000",
  "address": {
    "line1": "123 Sample Street",
    "city": "Chennai",
    "pincode": "600001"
  },
  "items": [
    {
      "sku": "SKU1",
      "qty": 2,
      "unit_price": "10.00"
    }
  ],
  "payment_mode": "PREPAID"
}
```

Successful response: HTTP 201

```json
{
  "order_id": "ORD-1001",
  "status": "CREATED",
  "total": "20.00"
}
```

The response also includes a `Location` header pointing to the newly created order.

#### GET `/v1/orders/{order_id}`

Retrieves an order by its ID.

Example response:

```json
{
  "order_id": "ORD-1001",
  "customer_name": "Test Customer",
  "phone": "9000000000",
  "address": {
    "line1": "123 Sample Street",
    "city": "Chennai",
    "pincode": "600001"
  },
  "items": [
    {
      "sku": "SKU1",
      "qty": 2,
      "unit_price": "10.00"
    }
  ],
  "payment_mode": "PREPAID",
  "cod_amount": null,
  "status": "CREATED",
  "total": "20.00"
}
```

#### GET `/v1/orders`

Lists orders with optional filtering and pagination.

Example:

```http
GET /v1/orders?status=CREATED&limit=10&offset=0
```

The response includes an `X-Total-Count` header.

Example response:

```json
[
  {
    "order_id": "ORD-1001",
    "status": "CREATED",
    "total": "20.00"
  }
]
```

#### DELETE `/v1/orders/{order_id}`

Cancels an order.

Successful response: HTTP 204 with an empty body.

If the shipment is already in transit, the API returns HTTP 409 because the order cannot be cancelled.

#### GET `/v1/orders/{order_id}/tracking`

Fetches tracking information from all configured courier partners.

The API contacts SwiftKart, BluePost, and DashLine concurrently.

Successful response:

```json
{
  "order_id": "ORD-1001",
  "results": [
    {
      "courier": "swiftkart",
      "status": "in_transit",
      "last_update": "2026-01-01T00:00:00+00:00"
    },
    {
      "courier": "bluepost",
      "status": "in_transit",
      "last_update": "2026-01-01T00:00:00+00:00"
    },
    {
      "courier": "dashline",
      "status": "in_transit",
      "last_update": "2026-01-01T00:00:00+00:00"
    }
  ],
  "errors": [],
  "partial": false
}
```

If one or more couriers fail, successful results are still returned.

Example partial response:

```json
{
  "order_id": "ORD-1001",
  "results": [
    {
      "courier": "swiftkart",
      "status": "in_transit",
      "last_update": "2026-01-01T00:00:00+00:00"
    }
  ],
  "errors": [
    {
      "courier": "bluepost",
      "reason": "timeout after 2.0s"
    }
  ],
  "partial": true
}
```

The response header `X-Partial-Result` mirrors the `partial` value.

### Courier Webhook

#### POST `/v1/webhooks/courier`

Receives tracking updates from courier providers.

Required headers:

```http
Content-Type: application/json
X-Signature: sha256=<hex-digest>
```

Example request:

```json
{
  "event_id": "evt-123",
  "awb": "ORD-1001",
  "status": "IN_TRANSIT",
  "occurred_at": "2026-01-01T00:00:00Z"
}
```

Possible responses:

| Status | Meaning |
|---|---|
| `202` | Valid event accepted. |
| `202` | Duplicate event accepted but not processed again. |
| `401` | Missing or invalid signature. |
| `422` | Invalid request payload or unsupported status. |

Example new-event response:

```json
{
  "accepted": true
}
```

Example duplicate-event response:

```json
{
  "accepted": true,
  "duplicate": true
}
```

## 7. API-Key Authentication

Protected order routes require the `X-API-Key` header.

Example:

```http
X-API-Key: key-123
```

The allowed keys are configured using the `API_KEYS` environment variable.

Example:

```env
API_KEYS=["key-123"]
```

Missing or invalid keys return HTTP 401.

The webhook endpoint does not use this API-key mechanism. It uses HMAC signature verification instead.

## 8. Asynchronous Courier Tracking (M6)

The tracking endpoint uses asynchronous HTTP requests to communicate with multiple courier providers.

Implementation: `src/tracking_api/couriers.py`

### Request flow

1. The API verifies that the requested order exists.
2. A shared `httpx.AsyncClient` is retrieved from the application lifespan.
3. Tracking requests are created for all configured courier providers.
4. `asyncio.gather()` executes the requests concurrently.
5. Each courier request has an individual timeout.
6. Successful responses and failures are collected separately.
7. The API returns combined tracking information.

### Important implementation details

- `httpx.AsyncClient` provides asynchronous HTTP communication.
- `asyncio.gather()` allows multiple courier requests to run concurrently.
- `return_exceptions=True` prevents one courier failure from discarding other successful responses.
- `asyncio.Semaphore` limits concurrent requests.
- `COURIER_TIMEOUT_SECONDS` controls the timeout.
- The response exposes individual courier errors and a `partial` indicator.

This allows the tracking API to remain useful even when one courier provider is temporarily unavailable.

## 9. Signed Webhooks and HMAC Verification (M8)

Courier providers send webhook events when shipment statuses change.

The API verifies each webhook before processing it.

### Verification flow

1. Read the exact raw request body.
2. Retrieve the `X-Signature` header.
3. Calculate the expected HMAC-SHA256 digest using `WEBHOOK_SECRET`.
4. Compare signatures using `hmac.compare_digest()`.
5. Reject invalid signatures with HTTP 401.
6. Validate the JSON payload using the Pydantic webhook model.
7. Check the event ID to prevent duplicate processing.
8. Schedule valid new events for background processing.
9. Update the corresponding order status using its AWB.

### Signature generation

PowerShell example:

```powershell
$secret = "replace-with-your-secret"
$body = '{"event_id":"evt-123","awb":"ORD-1001","status":"IN_TRANSIT","occurred_at":"2026-01-01T00:00:00Z"}'

$bytes = [System.Text.Encoding]::UTF8.GetBytes($body)

$hmac = New-Object System.Security.Cryptography.HMACSHA256 ([System.Text.Encoding]::UTF8.GetBytes($secret))

$hash = ($hmac.ComputeHash($bytes) | ForEach-Object {
    $_.ToString("x2")
}) -join ""

"sha256=$hash"
```

Python example:

```python
import hashlib
import hmac

secret = b"replace-with-your-secret"

body = (
    b'{"event_id":"evt-123","awb":"ORD-1001",'
    b'"status":"IN_TRANSIT",'
    b'"occurred_at":"2026-01-01T00:00:00Z"}'
)

signature = hmac.new(
    secret,
    body,
    hashlib.sha256,
).hexdigest()

print("sha256=" + signature)
```

**Important:** The signature must be generated from the exact raw body bytes sent in the request. Changing whitespace, encoding, or JSON formatting changes the signature.

### Webhook handling

- Duplicate event IDs are not processed twice within the running application process.
- Unknown AWBs are handled safely and logged.
- Invalid order-state transitions are rejected and logged.
- Webhook secrets are not logged or exposed.

## 10. Fake Courier Servers (M7)

The project includes a fake courier simulator to demonstrate concurrent tracking requests, response delays, and provider failures.

Start each courier in a separate PowerShell terminal.

### SwiftKart — Port 8001

```powershell
$env:COURIER_NAME="swiftkart"
$env:COURIER_DELAY_SECONDS="0.5"
$env:COURIER_FAILURE_RATE="0.0"

.\.venv\Scripts\python.exe -m uvicorn fake_couriers.app:app --host 127.0.0.1 --port 8001
```

### BluePost — Port 8002

```powershell
$env:COURIER_NAME="bluepost"
$env:COURIER_DELAY_SECONDS="0.5"
$env:COURIER_FAILURE_RATE="0.0"

.\.venv\Scripts\python.exe -m uvicorn fake_couriers.app:app --host 127.0.0.1 --port 8002
```

### DashLine — Port 8003

```powershell
$env:COURIER_NAME="dashline"
$env:COURIER_DELAY_SECONDS="0.5"
$env:COURIER_FAILURE_RATE="0.0"

.\.venv\Scripts\python.exe -m uvicorn fake_couriers.app:app --host 127.0.0.1 --port 8003
```

### Simulating failures

To simulate intermittent courier failures:

```powershell
$env:COURIER_FAILURE_RATE="0.2"
```

This configures a 20% failure probability. The simulator returns HTTP 503 for simulated failures.

## 11. Performance Comparison (M7)

The project includes a benchmark comparing three approaches to handling blocking HTTP calls in an asynchronous application.

Test environment:
- Windows
- Three fake courier servers
- `COURIER_DELAY_SECONDS=0.5`
- `COURIER_FAILURE_RATE=0`
- 20 concurrent tracking requests

### Measured results

| Approach | Total (s) | Health p95 (ms) | Health avg (ms) | Health max (ms) | Samples | Success | Failures |
|---|---:|---:|---:|---:|---:|---:|---:|
| A. Direct synchronous client in async route | 115.695 | 60818.738 | 54030.195 | 61573.020 | 2 | 8 | 12 |
| B. Synchronous client via `asyncio.to_thread()` | 15.797 | 12.864 | 73.490 | 8062.152 | 123 | 20 | 0 |
| C. Native async `httpx.AsyncClient` | 9.223 | 2898.023 | 608.402 | 8012.996 | 14 | 20 | 0 |

Command used:

```powershell
.\.venv\Scripts\python.exe -m tracking_api.blocking_demo --mode all --count 20 --port 8011
```

### Interpretation

**Approach A — Direct synchronous calls**

A synchronous HTTP request inside an async route blocks the event loop. Other requests, including health checks, may be delayed while the blocking operation runs.

**Approach B — `asyncio.to_thread()`**

The synchronous operation is moved to a worker thread, allowing the event loop to continue handling other work.

**Approach C — Native asynchronous HTTP**

`httpx.AsyncClient` performs non-blocking HTTP requests and is the approach used by the actual tracking gateway.

In this recorded run, native async had the lowest total execution time and completed all 20 requests successfully.

The health-check sample counts differ considerably between approaches. In particular, the low sample counts mean the p95 figures should be interpreted cautiously rather than treated as stable production latency measurements.

## 12. Request ID Middleware (M10)

Implementation: `src/tracking_api/middleware.py`

The middleware provides request correlation across application logs and HTTP responses.

### Request ID behavior

- Reads an incoming `X-Request-ID` header.
- Preserves the incoming ID if it passes validation.
- Generates a new ID if the incoming value is missing or invalid.
- Generated IDs use the `req-` prefix.
- Stores the request ID in a `ContextVar`.
- Makes the request ID available through request state.
- Adds `X-Request-ID` to HTTP responses.
- Resets the context variable in a `finally` block.

The middleware uses `contextvars.ContextVar` to maintain request-specific context when multiple asynchronous requests are handled concurrently.

### Request ID examples

Generated ID:

```text
req-5f36a1a364cc
```

Preserved incoming ID:

```text
my-req-1
```

The request ID is for tracing and correlation, not authentication.

## 13. Request Logging

Request logging is configured using Python's standard `logging` module.

Each request log contains:

- Timestamp
- Log level
- Request ID
- HTTP method
- Request path
- Response status code
- Processing duration

Example format:

```text
YYYY-MM-DD HH:MM:SS LEVEL <request_id> <METHOD> <PATH> <STATUS> <DURATION>ms
```

Example logs:

```text
2026-12-15 09:03:47 INFO req-5f36a1a364cc GET /health 200 2ms
2026-12-15 09:03:47 INFO my-req-1 GET /health 200 0ms
2026-12-15 09:03:47 INFO req-ed98a0b38e7d GET /v1/orders/ORD-9999 404 6ms
2026-12-15 09:03:47 INFO req-96e2e369bd78 POST /v1/webhooks/courier 401 1ms
```

Sensitive information such as API keys and webhook secrets should not be logged.

## 14. Processing-Time Header (M10)

The middleware measures request processing time using `time.perf_counter()`.

Every HTTP response includes:

```http
X-Process-Time-ms: 1.55
```

The value represents processing time in milliseconds.

The header is added when the response starts; for streaming responses, it does not necessarily represent the time taken to transmit the entire response body.

## 15. Health vs. Readiness

The application exposes two separate operational endpoints.

| Endpoint | Purpose |
|---|---|
| `/health` | Liveness check — confirms the application is responding. |
| `/ready` | Readiness check — checks whether required application resources are available. |

The readiness endpoint checks:
- Whether the shared HTTP client exists and is not closed.
- Whether the repository can be accessed.

It returns HTTP 200 when ready and HTTP 503 when a required resource is unavailable.

## 16. Docker Deployment

### Build the image

```powershell
docker build -t order-tracking-api .
```

### Run the container

```powershell
docker run -p 8000:8000 --env-file .env order-tracking-api
```

The Docker configuration:
- Runs the application as a non-root user.
- Excludes `.env` from the Docker build context using `.dockerignore`.
- Starts the application using Uvicorn.
- Exposes port 8000.

**Networking note:** The courier gateway currently uses localhost-based courier URLs. When the API runs inside a container, `localhost` refers to that container itself. Separate courier containers or host-based courier servers therefore require appropriate network configuration and reachable service URLs.

## 17. Manual Verification

The following checks can be performed using Postman or curl.

### 1. Request ID and processing time

Send:

```http
GET http://127.0.0.1:8000/health
```

Verify that the response contains:

```http
X-Request-ID
X-Process-Time-ms
```

Send another request with:

```http
X-Request-ID: my-trace-123
```

Verify that the response preserves the valid incoming request ID.

### 2. Readiness

```http
GET http://127.0.0.1:8000/ready
```

Expected: HTTP 200 with `"status": "ready"` when the application is initialized correctly.

### 3. Authentication and orders

- Create an order without an API key: expect HTTP 401.
- Create an order with a valid API key: expect HTTP 201.
- Retrieve the created order: expect HTTP 200.
- Retrieve a nonexistent order: expect HTTP 404.
- Cancel an eligible order: expect HTTP 204.
- Attempt to cancel an order in transit: expect HTTP 409.

### 4. Courier tracking

1. Start all three fake courier servers.
2. Create an order.
3. Call its tracking endpoint.
4. Verify that results from the courier providers are aggregated.
5. Simulate a provider failure.
6. Verify that successful results are preserved and `partial` becomes `true`.

### 5. Webhook verification

1. Configure `WEBHOOK_SECRET`.
2. Create an order.
3. Generate a signature for a valid webhook payload.
4. Send the webhook with the `X-Signature` header.
5. Repeat the same event ID.
6. Verify duplicate-event handling.
7. Send an invalid signature and verify HTTP 401.

### 6. Docker verification

Build and run the Docker image, then verify:

```powershell
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/ready
```

For protected order endpoints, include the `X-API-Key` header.

## 18. Code Quality Checks

Run the following commands from the project root:

```powershell
black .
ruff check .
mypy src
git diff --check
```

These commands check formatting, linting, static typing, and whitespace errors.

## 19. Known Limitations

- **In-memory storage:** Orders and processed webhook event IDs are stored in memory and are lost when the application restarts.
- **Single-process state:** The in-memory repository is not shared across multiple worker processes or separate application instances.
- **Webhook background processing:** FastAPI `BackgroundTasks` runs within the application process; it is not a durable message queue.
- **Webhook event persistence:** Duplicate protection is limited to the lifetime of the current in-memory repository.
- **Courier configuration:** Courier base URLs are currently defined in the gateway implementation and require network-aware configuration for containerized deployments.
- **Automated tests:** M9 was intentionally skipped as instructed.
- **Benchmark scope:** The recorded performance results are local measurements, not production load-test guarantees.
- **Docker verification:** Docker and Postman GUI verification were not executed as part of the documented change.

## 20. Project Summary

The Unified Order Tracking API demonstrates:

- Building REST APIs using FastAPI.
- Data validation using Pydantic.
- Dependency injection and API-key authentication.
- In-memory repository and domain-level business rules.
- Asynchronous HTTP communication using HTTPX.
- Concurrent execution using `asyncio`.
- Timeout and partial-failure handling.
- Secure webhook verification using HMAC-SHA256.
- Duplicate-event protection.
- Background task processing.
- Request tracing using `ContextVar`.
- Python logging and middleware.
- Health and readiness checks.
- Docker containerization.

The project brings multiple courier tracking providers behind a single API, allowing clients to retrieve consolidated tracking information while handling provider failures independently.
