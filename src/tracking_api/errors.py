"""
Milestone: M5 - Domain Exceptions
Author: Utakarsh Jain

Purpose:
Define domain exceptions and centralized exception handlers
for consistent JSON error responses.
"""

from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException


class OrderNotFound(Exception):
    """Raised when the requested order does not exist."""

    def __init__(self, order_id: str) -> None:
        self.order_id = order_id
        super().__init__(f"Order {order_id} not found")


class InvalidOrderState(Exception):
    """Raised when an order cannot perform the requested operation."""

    def __init__(self, message: str) -> None:
        super().__init__(message)


def get_request_id(request: Request) -> str:
    """Get the request ID from middleware context/state or generate one."""
    state_request_id = getattr(request.state, "request_id", None)
    if isinstance(state_request_id, str) and state_request_id:
        return state_request_id

    try:
        from tracking_api.middleware import get_request_id as get_context_request_id

        context_request_id = get_context_request_id()
    except ImportError:
        context_request_id = "-"
    if context_request_id and context_request_id != "-":
        return context_request_id

    # Fallback for cases where middleware is not active (e.g., isolated tests).
    generated = f"req-{uuid4().hex[:12]}"
    request.state.request_id = generated
    return generated


def create_error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: list[dict[str, str]] | None = None,
) -> JSONResponse:
    """Create a consistent JSON error response."""

    error: dict[str, object] = {
        "code": code,
        "message": message,
        "request_id": get_request_id(request),
    }

    if details is not None:
        error["details"] = details

    return JSONResponse(
        status_code=status_code,
        content={"error": error},
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register centralized handlers for application exceptions."""

    @app.exception_handler(OrderNotFound)
    async def order_not_found_handler(
        request: Request,
        exc: OrderNotFound,
    ) -> JSONResponse:
        return create_error_response(
            request=request,
            status_code=404,
            code="ORDER_NOT_FOUND",
            message=str(exc),
        )

    @app.exception_handler(InvalidOrderState)
    async def invalid_order_state_handler(
        request: Request,
        exc: InvalidOrderState,
    ) -> JSONResponse:
        return create_error_response(
            request=request,
            status_code=409,
            code="INVALID_ORDER_STATE",
            message=str(exc),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        details = [
            {
                "field": ".".join(str(part) for part in error["loc"]),
                "issue": error["msg"],
            }
            for error in exc.errors()
        ]

        return create_error_response(
            request=request,
            status_code=422,
            code="VALIDATION_ERROR",
            message="Request validation failed",
            details=details,
        )

    @app.exception_handler(ValidationError)
    async def pydantic_validation_error_handler(
        request: Request,
        exc: ValidationError,
    ) -> JSONResponse:
        details = [
            {
                "field": ".".join(str(part) for part in error["loc"]),
                "issue": error["msg"],
            }
            for error in exc.errors()
        ]

        return create_error_response(
            request=request,
            status_code=422,
            code="VALIDATION_ERROR",
            message="Request validation failed",
            details=details,
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        status_codes = {
            401: "AUTHENTICATION_ERROR",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            409: "CONFLICT",
        }

        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": status_codes.get(
                        exc.status_code,
                        "HTTP_ERROR",
                    ),
                    "message": str(exc.detail),
                    "request_id": get_request_id(request),
                }
            },
            headers=exc.headers,
        )

    @app.exception_handler(Exception)
    async def unexpected_exception_handler(
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        return create_error_response(
            request=request,
            status_code=500,
            code="INTERNAL",
            message="Internal server error",
        )
