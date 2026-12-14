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

## API Documentation

- Swagger UI: http://127.0.0.1:8000/docs
- OpenAPI Schema: http://127.0.0.1:8000/openapi.json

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
