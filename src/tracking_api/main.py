"""
Milestone: M4 - Configuration and Security
Author: Utakarsh Jain

Purpose:
Expose secure REST endpoints for creating, retrieving, listing,
and cancelling customer orders.
"""

from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    HTTPException,
    Query,
    Response,
)

from tracking_api.deps import get_repository, verify_api_key
from tracking_api.models import OrderCreate, OrderResponse, OrderSummary
from tracking_api.repository import InMemoryOrderRepository, StoredOrder

app = FastAPI(
    title="Unified Order Tracking API",
    description="An internal API for unified order tracking.",
    version="0.1.0",
)

# Protect every endpoint registered under /v1.
router = APIRouter(
    prefix="/v1",
    dependencies=[Depends(verify_api_key)],
)


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Return the service health and version."""
    return {
        "status": "ok",
        "version": "0.1.0",
    }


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
    try:
        stored_order = repository.get_order(order_id)
    except KeyError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        ) from error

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
    try:
        repository.cancel_order(order_id)
    except KeyError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        ) from error
    except ValueError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error),
        ) from error

    return Response(status_code=204)


def build_order_response(stored_order: StoredOrder) -> OrderResponse:
    """Convert an internal order record into a public response."""
    return OrderResponse(
        order_id=stored_order.order_id,
        **stored_order.order.model_dump(),
        status=stored_order.status,
        total=stored_order.total,
    )


app.include_router(router)
