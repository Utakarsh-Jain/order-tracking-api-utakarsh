"""
Milestone: M10 - Request IDs, Logging and Docker Containerization
Author: Utakarsh Jain

Purpose:
Provide request ID propagation, request logging, and response timing.
"""

from __future__ import annotations

import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable, MutableMapping
from contextvars import ContextVar, Token
from typing import Any

from starlette.requests import Request

REQUEST_ID_HEADER = "X-Request-ID"
PROCESS_TIME_HEADER = "X-Process-Time-ms"
MAX_REQUEST_ID_LENGTH = 128
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:/=-]+$")

request_id_ctx_var: ContextVar[str] = ContextVar("request_id", default="-")


def get_request_id() -> str:
    """Return the current request ID from context."""
    return request_id_ctx_var.get()


def _sanitize_request_id(value: str | None) -> str | None:
    """Validate an incoming request ID and return a safe value."""
    if value is None:
        return None
    candidate = value.strip()
    if not candidate or len(candidate) > MAX_REQUEST_ID_LENGTH:
        return None
    if not _REQUEST_ID_PATTERN.fullmatch(candidate):
        return None
    return candidate


def _build_request_id(incoming: str | None) -> str:
    """Use a valid incoming request ID or generate a new one."""
    return _sanitize_request_id(incoming) or f"req-{uuid.uuid4().hex[:12]}"


class RequestContextLogFilter(logging.Filter):
    """Inject the current request ID into log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_request_id()
        return True


def configure_request_logging() -> logging.Logger:
    """Configure and return the application request logger."""
    logger = logging.getLogger("tracking_api.request")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter(
                fmt="%(asctime)s %(levelname)s %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )
        handler.addFilter(RequestContextLogFilter())
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger


class RequestContextMiddleware:
    """ASGI middleware for request IDs, process timing, and request logging."""

    def __init__(
        self, app: Callable[..., Awaitable[None]], logger: logging.Logger | None = None
    ) -> None:
        self.app = app
        self.logger = logger or configure_request_logging()

    async def __call__(
        self,
        scope: MutableMapping[str, Any],
        receive: Callable[[], Awaitable[MutableMapping[str, Any]]],
        send: Callable[[MutableMapping[str, Any]], Awaitable[None]],
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive=receive)
        request_id = _build_request_id(request.headers.get(REQUEST_ID_HEADER))
        token: Token[str] = request_id_ctx_var.set(request_id)
        scope.setdefault("state", {})
        scope["state"]["request_id"] = request_id

        start_time = time.perf_counter()
        status_code = 500
        response_started = False
        logged = False

        async def send_wrapper(message: MutableMapping[str, Any]) -> None:
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                status_code = int(message.get("status", 500))
                headers = list(message.get("headers", []))
                headers.append(
                    (REQUEST_ID_HEADER.lower().encode(), request_id.encode())
                )
                duration_ms = (time.perf_counter() - start_time) * 1000
                headers.append(
                    (
                        PROCESS_TIME_HEADER.lower().encode(),
                        f"{duration_ms:.2f}".encode(),
                    )
                )
                message["headers"] = headers
                response_started = True
            await send(message)

        def log_request(final_status: int) -> None:
            nonlocal logged
            if logged:
                return
            duration_ms = (time.perf_counter() - start_time) * 1000
            level = logging.INFO if final_status < 500 else logging.ERROR
            self.logger.log(
                level,
                "%s %s %s %s %dms",
                request_id,
                request.method,
                request.url.path,
                final_status,
                int(duration_ms),
            )
            logged = True

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            # Ensure failures are logged once. If response already started, log
            # the observed status; otherwise log as 500.
            log_request(status_code if response_started else 500)
            raise
        else:
            if response_started:
                log_request(status_code)
        finally:
            request_id_ctx_var.reset(token)
