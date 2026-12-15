"""
Milestone: M6 - Async Courier Fan-out
Author: Utakarsh Jain

Purpose:
Expose secure REST endpoints for order management
with centralized exception handling and shared HTTP client lifecycle.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

import httpx
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    FastAPI,
    Query,
    Request,
    Response,
)
from fastapi.responses import JSONResponse

from tracking_api.couriers import CourierGateway
from tracking_api.deps import (
    get_http_client,
    get_repository,
    verify_api_key,
)
from tracking_api.errors import register_exception_handlers
from tracking_api.middleware import RequestContextMiddleware
from tracking_api.models import (
    OrderCreate,
    OrderResponse,
    OrderSummary,
    TrackingResponse,
)
from tracking_api.repository import InMemoryOrderRepository, StoredOrder
from tracking_api.webhooks import process_webhook_event, read_verified_webhook_event


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Manage the lifecycle of the shared asynchronous HTTP client."""
    async with httpx.AsyncClient() as client:
        application.state.http_client = client
        yield


app = FastAPI(
    title="Unified Order Tracking API",
    description="An internal API for unified order tracking.",
    version="0.1.0",
    lifespan=lifespan,
)

register_exception_handlers(app)
app.add_middleware(RequestContextMiddleware)

# Protect every endpoint registered under /v1.
router = APIRouter(
    prefix="/v1",
    dependencies=[Depends(verify_api_key)],
)


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Return the service liveness status and version."""
    return {
        "status": "ok",
        "version": "0.1.0",
    }


@app.get("/ready")
async def readiness_check(request: Request) -> Response:
    """Return readiness status based on required application resources."""
    checks: dict[str, str] = {}

    http_client = getattr(request.app.state, "http_client", None)
    if isinstance(http_client, httpx.AsyncClient) and not http_client.is_closed:
        checks["http_client"] = "ok"
    else:
        checks["http_client"] = "unavailable"

    repository_ready = False
    repository = get_repository()
    if repository is None:  # defensive; should not happen
        checks["repository"] = "unavailable"
    else:
        try:
            # Lightweight check: repository object is initialized and usable.
            repository.list_orders(limit=1, offset=0)
        except (RuntimeError, ValueError, TypeError):
            checks["repository"] = "unavailable"
        else:
            repository_ready = True
            checks["repository"] = "ok"

    is_ready = checks.get("http_client") == "ok" and repository_ready
    payload = {"status": "ready" if is_ready else "not_ready", "checks": checks}
    return JSONResponse(
        status_code=200 if is_ready else 503,
        content=payload,
    )


@router.post(
    "/orders",
    response_model=OrderSummary,
    status_code=201,
)
async def create_order(
    order: OrderCreate,
    response: Response,
    repository: Annotated[
        InMemoryOrderRepository,
        Depends(get_repository),
    ],
) -> OrderSummary:
    """Create a new order and return its summary."""
    stored_order = repository.create_order(order)

    response.headers["Location"] = f"/v1/orders/{stored_order.order_id}"

    return OrderSummary(
        order_id=stored_order.order_id,
        status=stored_order.status,
        total=stored_order.total,
    )


@router.get(
    "/orders/{order_id}",
    response_model=OrderResponse,
)
async def get_order(
    order_id: str,
    repository: Annotated[
        InMemoryOrderRepository,
        Depends(get_repository),
    ],
) -> OrderResponse:
    """Retrieve complete public details of an order."""
    stored_order = repository.get_order(order_id)

    return build_order_response(stored_order)


@router.get(
    "/orders",
    response_model=list[OrderSummary],
)
async def list_orders(
    response: Response,
    repository: Annotated[
        InMemoryOrderRepository,
        Depends(get_repository),
    ],
    order_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=10, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[OrderSummary]:
    """List orders with optional status filtering and pagination."""
    orders, total_count = repository.list_orders(
        status=order_status,
        limit=limit,
        offset=offset,
    )

    response.headers["X-Total-Count"] = str(total_count)

    return [
        OrderSummary(
            order_id=order.order_id,
            status=order.status,
            total=order.total,
        )
        for order in orders
    ]


@router.delete(
    "/orders/{order_id}",
    status_code=204,
    response_class=Response,
)
async def cancel_order(
    order_id: str,
    repository: Annotated[
        InMemoryOrderRepository,
        Depends(get_repository),
    ],
) -> Response:
    """Cancel an order if its shipment is not in transit."""
    repository.cancel_order(order_id)

    return Response(status_code=204)


@router.get(
    "/orders/{order_id}/tracking",
    response_model=TrackingResponse,
)
async def get_order_tracking(
    order_id: str,
    response: Response,
    repository: Annotated[
        InMemoryOrderRepository,
        Depends(get_repository),
    ],
    client: Annotated[
        httpx.AsyncClient,
        Depends(get_http_client),
    ],
) -> TrackingResponse:
    """Fetch tracking information from all courier partners."""
    repository.get_order(order_id)

    gateway = CourierGateway(client)
    tracking_data = await gateway.get_tracking(order_id)

    response.headers["X-Partial-Result"] = str(tracking_data["partial"]).lower()

    return TrackingResponse(
        order_id=order_id,
        **tracking_data,
    )


def build_order_response(stored_order: StoredOrder) -> OrderResponse:
    """Convert an internal order record into a public response."""
    return OrderResponse(
        order_id=stored_order.order_id,
        **stored_order.order.model_dump(),
        status=stored_order.status,
        total=stored_order.total,
    )


@app.post(
    "/v1/webhooks/courier",
    status_code=202,
)
async def receive_courier_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    repository: Annotated[
        InMemoryOrderRepository,
        Depends(get_repository),
    ],
) -> dict[str, bool]:
    """Accept a signed courier webhook and process it in the background."""
    event, _body = await read_verified_webhook_event(request)

    is_new = repository.try_begin_event_processing(event.event_id)
    if not is_new:
        return {"accepted": True, "duplicate": True}

    background_tasks.add_task(process_webhook_event, event, repository)
    return {"accepted": True}


app.include_router(router)
