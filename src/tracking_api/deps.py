"""
Milestone: M6 - Async Courier Fan-out
Author: Utakarsh Jain

Purpose:
Provide shared repository access, API key authentication,
and the application's shared asynchronous HTTP client.
"""

from typing import cast

import httpx
from fastapi import Header, HTTPException, Request, status

from tracking_api.config import settings
from tracking_api.repository import InMemoryOrderRepository

# Maintain one shared repository instance for the application.
repository = InMemoryOrderRepository()


def get_repository() -> InMemoryOrderRepository:
    """Return the shared in-memory order repository."""
    return repository


def verify_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    """Validate the API key supplied through the request header."""
    if x_api_key is None or x_api_key not in settings.api_keys:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key.",
        )


def get_http_client(request: Request) -> httpx.AsyncClient:
    """Return the shared asynchronous HTTP client."""
    return cast(httpx.AsyncClient, request.app.state.http_client)
