"""
Milestone: M4 - Configuration and Security
Author: Utakarsh Jain

Purpose:
Provide shared repository access and API key authentication
through FastAPI dependencies.
"""

from fastapi import Header, HTTPException, status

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
