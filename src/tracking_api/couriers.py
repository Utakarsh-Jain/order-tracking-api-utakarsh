"""
Milestone: M6 - Async Courier Fan-out
Author: Utakarsh Jain

Purpose:
Fetch tracking information from multiple courier partners
concurrently with configurable timeouts and partial failure handling.
"""

import asyncio
from typing import Any

import httpx

from tracking_api.config import settings

COURIER_URLS = {
    "swiftkart": "http://localhost:8001",
    "bluepost": "http://localhost:8002",
    "dashline": "http://localhost:8003",
}

MAX_CONCURRENT_REQUESTS = 3


class CourierGateway:
    """Coordinate asynchronous tracking requests across couriers."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        """Initialize the gateway with a shared HTTP client."""
        self.client = client
        self.timeout = settings.courier_timeout_seconds
        self.semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)

    async def fetch_tracking(
        self,
        courier: str,
        base_url: str,
        order_id: str,
    ) -> dict[str, Any]:
        """Fetch tracking information from one courier."""
        async with self.semaphore:
            response = await self.client.get(
                f"{base_url}/tracking/{order_id}",
                timeout=self.timeout,
            )
            response.raise_for_status()
            result: dict[str, Any] = response.json()

            return {
                "courier": courier,
                **result,
            }

    async def get_tracking(self, order_id: str) -> dict[str, Any]:
        """Fetch tracking results from all couriers concurrently."""
        tasks = [
            self.fetch_tracking(courier, base_url, order_id)
            for courier, base_url in COURIER_URLS.items()
        ]

        responses = await asyncio.gather(
            *tasks,
            return_exceptions=True,
        )

        results: list[dict[str, Any]] = []
        errors: list[dict[str, str]] = []

        for courier, result in zip(COURIER_URLS, responses):
            if isinstance(result, BaseException):
                if isinstance(result, httpx.TimeoutException):
                    reason = f"timeout after {self.timeout}s"
                else:
                    reason = str(result) or type(result).__name__

                errors.append(
                    {
                        "courier": courier,
                        "reason": reason,
                    }
                )
            else:
                results.append(result)

        return {
            "results": results,
            "errors": errors,
            "partial": bool(errors),
        }
