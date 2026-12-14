"""
Milestone: M1 - Minimal FastAPI Service
Author: Utakarsh Jain

Purpose:
Create the FastAPI application and expose a health endpoint.
"""

from fastapi import FastAPI

app = FastAPI(
    title="Unified Order Tracking API",
    description="An internal API for unified order tracking.",
    version="0.1.0",
)


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Return the service health and version."""
    return {
        "status": "ok",
        "version": "0.1.0",
    }
