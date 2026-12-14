"""
Milestone: M7 - Fake Courier Server and the Blocking Trap
Author: Utakarsh Jain

Purpose:
Demonstrate how blocking I/O inside async routes affects event-loop responsiveness.
"""

from __future__ import annotations

import argparse
import asyncio
import math
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import uvicorn
from fastapi import FastAPI

# Allow running the demo without installing the sibling Project 1 package.
PROJECT1_SRC = Path(__file__).resolve().parents[3] / "courier-client-utakarsh" / "src"
if str(PROJECT1_SRC) not in sys.path:
    sys.path.insert(0, str(PROJECT1_SRC))

from courier_client.client import FastShipClient  # type: ignore[import-not-found]

COURIER_URLS = {
    "swiftkart": "http://localhost:8001",
    "bluepost": "http://localhost:8002",
    "dashline": "http://localhost:8003",
}


@dataclass
class BenchmarkResult:
    """Store benchmark measurements for one approach."""

    approach: str
    total_seconds: float
    health_p95_ms: float
    health_avg_ms: float
    health_max_ms: float
    health_samples: int
    tracking_success: int
    tracking_failures: int


def percentile(values: list[float], p: float) -> float:
    """Return the p-th percentile using linear interpolation."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * (p / 100)
    lower = math.floor(rank)
    upper = math.ceil(rank)
    if lower == upper:
        return ordered[lower]
    weight = rank - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def fetch_tracking_sync(courier: str, base_url: str, order_id: str) -> dict[str, Any]:
    """Fetch tracking using the existing synchronous Project 1 client.

    The fake courier exposes /tracking/{order_id} (compatible with the M6
    gateway schema), which differs from FastShip's /shipments/{awb} schema.
    We reuse FastShipClient's synchronous HTTP stack (requests session,
    retries, timeout, error handling, logging) by calling its internal request
    method against that endpoint. This keeps the demo focused on the blocking
    behavior of synchronous I/O inside an async route.
    """
    with FastShipClient(token="demo-token", base_url=base_url, timeout=10) as client:
        response = client._request(
            "GET",
            f"/tracking/{order_id}",
            expected_status=200,
        )
        data: dict[str, Any] = response.json()
        return {"courier": courier, **data}


async def fetch_tracking_async(
    client: httpx.AsyncClient,
    courier: str,
    base_url: str,
    order_id: str,
) -> dict[str, Any]:
    """Fetch tracking using the native asynchronous HTTPX client."""
    response = await client.get(f"{base_url}/tracking/{order_id}", timeout=10.0)
    response.raise_for_status()
    data: dict[str, Any] = response.json()
    return {"courier": courier, **data}


def build_demo_app() -> FastAPI:
    """Build an isolated demo app that exposes the three approaches."""
    from collections.abc import AsyncIterator
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            app.state.async_client = client
            yield

    demo = FastAPI(title="Blocking Trap Demo", lifespan=lifespan)

    @demo.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @demo.get("/demo/blocking/{order_id}")
    async def blocking_route(order_id: str) -> dict[str, Any]:
        """Approach A: direct synchronous call inside an async route (BAD)."""
        results = []
        for courier, base_url in COURIER_URLS.items():
            results.append(fetch_tracking_sync(courier, base_url, order_id))
        return {"order_id": order_id, "results": results, "approach": "blocking"}

    @demo.get("/demo/thread/{order_id}")
    async def thread_route(order_id: str) -> dict[str, Any]:
        """Approach B: synchronous call offloaded with asyncio.to_thread()."""
        tasks = [
            asyncio.to_thread(fetch_tracking_sync, courier, base_url, order_id)
            for courier, base_url in COURIER_URLS.items()
        ]
        results = list(await asyncio.gather(*tasks))
        return {"order_id": order_id, "results": results, "approach": "thread"}

    @demo.get("/demo/async/{order_id}")
    async def async_route(order_id: str) -> dict[str, Any]:
        """Approach C: native asynchronous HTTPX client (production approach)."""
        client: httpx.AsyncClient = demo.state.async_client
        tasks = [
            fetch_tracking_async(client, courier, base_url, order_id)
            for courier, base_url in COURIER_URLS.items()
        ]
        results = list(await asyncio.gather(*tasks))
        return {"order_id": order_id, "results": results, "approach": "async"}

    return demo


def create_demo_app() -> FastAPI:
    """Factory for uvicorn --factory."""
    return build_demo_app()


async def measure_health_latency(
    base_url: str,
    stop_event: asyncio.Event,
    interval_seconds: float = 0.05,
) -> list[float]:
    """Poll /health from outside the server and record latencies in ms."""
    latencies: list[float] = []
    async with httpx.AsyncClient(timeout=30.0) as client:
        while not stop_event.is_set():
            start = time.perf_counter()
            try:
                response = await client.get(f"{base_url}/health")
                response.raise_for_status()
                latencies.append((time.perf_counter() - start) * 1000)
            except httpx.HTTPError:
                # Record failed/slow probes as time spent so far.
                latencies.append((time.perf_counter() - start) * 1000)
            await asyncio.sleep(interval_seconds)
    return latencies


async def run_tracking_requests(
    base_url: str,
    endpoint: str,
    count: int,
) -> tuple[int, int]:
    """Run concurrent tracking requests against a demo endpoint."""
    successes = 0
    failures = 0

    async def one(i: int) -> None:
        nonlocal successes, failures
        order_id = f"ORD-{1000 + i}"
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.get(f"{base_url}{endpoint}/{order_id}")
                response.raise_for_status()
            successes += 1
        except (httpx.HTTPError, RuntimeError, OSError):
            failures += 1

    await asyncio.gather(*(one(i) for i in range(count)))
    return successes, failures


async def benchmark_mode(
    mode: str,
    count: int,
    port: int,
) -> BenchmarkResult:
    """Start a demo server for one mode, load it, and measure /health latency."""
    endpoint_map = {
        "blocking": "/demo/blocking",
        "thread": "/demo/thread",
        "async": "/demo/async",
    }
    label_map = {
        "blocking": "A. Direct sync client in async route (blocking)",
        "thread": "B. Sync client via asyncio.to_thread()",
        "async": "C. Native async httpx.AsyncClient",
    }

    app = build_demo_app()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)

    server_task = asyncio.create_task(server.serve())
    # Wait for server to start.
    for _ in range(100):
        if server.started:
            break
        await asyncio.sleep(0.05)
    if not server.started:
        server.should_exit = True
        await server_task
        raise RuntimeError(f"Demo server failed to start on port {port}")

    base_url = f"http://127.0.0.1:{port}"
    stop_event = asyncio.Event()
    health_task = asyncio.create_task(measure_health_latency(base_url, stop_event))

    # Baseline probe window.
    await asyncio.sleep(0.2)

    started = time.perf_counter()
    successes, failures = await run_tracking_requests(
        base_url=base_url,
        endpoint=endpoint_map[mode],
        count=count,
    )
    total_seconds = time.perf_counter() - started

    # Small drain window.
    await asyncio.sleep(0.1)
    stop_event.set()
    health_latencies = await health_task

    server.should_exit = True
    await server_task

    avg = (sum(health_latencies) / len(health_latencies)) if health_latencies else 0.0
    return BenchmarkResult(
        approach=label_map[mode],
        total_seconds=total_seconds,
        health_p95_ms=percentile(health_latencies, 95),
        health_avg_ms=avg,
        health_max_ms=max(health_latencies) if health_latencies else 0.0,
        health_samples=len(health_latencies),
        tracking_success=successes,
        tracking_failures=failures,
    )


def print_result(result: BenchmarkResult) -> None:
    """Print a benchmark result in a readable format."""
    print(f"\n{result.approach}")
    print(f"  total_time_seconds: {result.total_seconds:.3f}")
    print(f"  health_p95_ms:      {result.health_p95_ms:.3f}")
    print(f"  health_avg_ms:      {result.health_avg_ms:.3f}")
    print(f"  health_max_ms:      {result.health_max_ms:.3f}")
    print(f"  health_samples:     {result.health_samples}")
    print(f"  tracking_success:   {result.tracking_success}")
    print(f"  tracking_failures:  {result.tracking_failures}")


async def async_main(args: argparse.Namespace) -> None:
    """Run the selected benchmark modes."""
    modes = ["blocking", "thread", "async"] if args.mode == "all" else [args.mode]

    print("Blocking trap benchmark")
    print(f"concurrent_tracking_requests: {args.count}")
    print(f"courier_urls: {COURIER_URLS}")
    print("note: start the 3 fake courier servers before running this")

    # Quick connectivity check.
    async with httpx.AsyncClient(timeout=5.0) as probe:
        for name, url in COURIER_URLS.items():
            try:
                response = await probe.get(f"{url}/health")
                response.raise_for_status()
                print(f"  ok: {name} ({url})")
            except httpx.HTTPError as exc:
                print(f"  WARNING: {name} at {url} not reachable: {exc}")

    results: list[BenchmarkResult] = []
    for index, mode in enumerate(modes):
        result = await benchmark_mode(
            mode=mode,
            count=args.count,
            port=args.port + index,
        )
        results.append(result)
        print_result(result)

    if len(results) > 1:
        print("\nSummary (health latency while 20 tracking requests run)")
        print(f"{'Approach':<52} {'p95 ms':>10} {'avg ms':>10} {'max ms':>10}")
        print("-" * 86)
        for result in results:
            print(
                f"{result.approach:<52} {result.health_p95_ms:>10.3f} "
                f"{result.health_avg_ms:>10.3f} {result.health_max_ms:>10.3f}"
            )
        print(
            "\nInterpretation: Approach A blocks the event loop, so /health latency "
            "spikes while tracking runs. Approaches B and C keep the event loop "
            "responsive, with C (native async) being the production choice."
        )


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="Compare blocking vs async tracking calls."
    )
    parser.add_argument(
        "--mode",
        choices=["blocking", "thread", "async", "all"],
        default="all",
        help="Which approach to run.",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=20,
        help="Number of concurrent tracking requests.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8011,
        help="Base port for the temporary demo server(s).",
    )
    return parser


def main() -> None:
    """CLI entry point."""
    parser = build_parser()
    args = parser.parse_args()
    asyncio.run(async_main(args))


if __name__ == "__main__":
    main()
