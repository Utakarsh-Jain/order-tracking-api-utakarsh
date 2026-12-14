"""
Milestone: M7 - Fake Courier Server and the Blocking Trap
Author: Utakarsh Jain

Purpose:
Provide a configurable fake courier API for local integration testing.
"""

import asyncio
import os
import random
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, HTTPException

app = FastAPI(title="Fake Courier API", version="0.1.0")

COURIER_NAME = os.getenv("COURIER_NAME", "swiftkart").strip().lower()
COURIER_DELAY_SECONDS = float(os.getenv("COURIER_DELAY_SECONDS", "0"))
COURIER_FAILURE_RATE = float(os.getenv("COURIER_FAILURE_RATE", "0"))

SUPPORTED_COURIERS = {"swiftkart", "bluepost", "dashline"}


def _courier_name() -> str:
    """Return the configured courier name."""
    return COURIER_NAME or "swiftkart"


def _status_for_order(order_id: str) -> str:
    """Return a deterministic-looking tracking status for an order."""
    statuses = ["created", "in_transit", "out_for_delivery", "delivered"]
    index = sum(ord(char) for char in order_id) % len(statuses)
    return statuses[index]


@app.get("/health")
async def health() -> dict[str, str]:
    """Return the fake courier health status."""
    return {"status": "ok", "courier": _courier_name()}


@app.get("/tracking/{order_id}")
async def get_tracking(order_id: str) -> dict[str, Any]:
    """Return a simulated tracking response for an order."""
    if COURIER_DELAY_SECONDS > 0:
        await asyncio.sleep(COURIER_DELAY_SECONDS)

    if COURIER_FAILURE_RATE > 0 and random.random() < COURIER_FAILURE_RATE:
        raise HTTPException(
            status_code=503,
            detail=f"{_courier_name()} is temporarily unavailable",
        )

    courier = _courier_name()
    return {
        "courier": courier,
        "status": _status_for_order(order_id),
        "last_update": datetime.now(UTC).isoformat(),
        "order_id": order_id,
        "source": "fake-courier",
    }
