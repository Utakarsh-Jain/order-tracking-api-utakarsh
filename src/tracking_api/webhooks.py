"""
Milestone: M8 - Signed Webhooks and Background Processing
Author: Utakarsh Jain

Purpose:
Verify signed courier webhooks and process them safely in the background.
"""

from __future__ import annotations

import hashlib
import hmac
import logging

from fastapi import HTTPException, Request, status

from tracking_api.config import settings
from tracking_api.errors import InvalidOrderState, OrderNotFound
from tracking_api.models import WebhookEvent
from tracking_api.repository import InMemoryOrderRepository

logger = logging.getLogger(__name__)

SIGNATURE_PREFIX = "sha256="


def _compute_signature(secret: str, body: bytes) -> str:
    """Compute the expected HMAC-SHA256 signature for a raw request body."""
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"{SIGNATURE_PREFIX}{digest}"


def verify_webhook_signature(body: bytes, signature_header: str | None) -> None:
    """Validate the webhook signature using the raw request body.

    The signature must use the format `sha256=<hex digest>`. Comparison uses
    constant-time equality to avoid timing leaks. The secret is never logged.
    """
    secret = settings.webhook_secret
    if not signature_header or not signature_header.startswith(SIGNATURE_PREFIX):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing webhook signature.",
        )

    if not secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing webhook signature.",
        )

    expected = _compute_signature(secret, body)
    if not hmac.compare_digest(signature_header, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing webhook signature.",
        )


async def read_verified_webhook_event(request: Request) -> tuple[WebhookEvent, bytes]:
    """Read the raw body, verify its signature, then parse the webhook payload.

    Signature verification happens before the payload is trusted or processed.
    """
    body = await request.body()
    signature_header = request.headers.get("X-Signature")
    verify_webhook_signature(body, signature_header)

    # Parse after verification so untrusted payloads are not processed.
    payload = WebhookEvent.model_validate_json(body)
    return payload, body


def process_webhook_event(
    event: WebhookEvent,
    repository: InMemoryOrderRepository,
) -> None:
    """Apply a verified webhook event to the order repository.

    Unknown orders are handled safely without crashing the application.
    The webhook secret is never logged.
    """
    try:
        repository.update_order_status_by_awb(event.awb, event.status)
        logger.info(
            "Webhook event processed event_id=%s awb=%s status=%s occurred_at=%s",
            event.event_id,
            event.awb,
            event.status,
            event.occurred_at,
        )
    except OrderNotFound:
        # Do not crash background processing for unknown/late webhooks.
        logger.warning(
            "Webhook event for unknown order ignored event_id=%s awb=%s status=%s",
            event.event_id,
            event.awb,
            event.status,
        )
    except InvalidOrderState:
        # Keep background processing safe; do not break application state.
        logger.warning(
            "Webhook event rejected by domain rules event_id=%s awb=%s status=%s",
            event.event_id,
            event.awb,
            event.status,
        )
    except Exception:
        # Never crash the app from a background task; log without secrets.
        logger.exception(
            "Webhook event processing failed event_id=%s awb=%s",
            event.event_id,
            event.awb,
        )
