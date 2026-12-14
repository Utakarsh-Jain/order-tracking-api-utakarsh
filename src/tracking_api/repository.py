"""
Milestone: M5 - Domain Exceptions
Author: Utakarsh Jain

Purpose:
Manage order records using an in-memory repository
and raise custom domain exceptions.
"""

from dataclasses import dataclass
from decimal import Decimal

from tracking_api.errors import InvalidOrderState, OrderNotFound
from tracking_api.models import OrderCreate, OrderStatus


@dataclass
class StoredOrder:
    """Represent an order stored internally by the repository."""

    order_id: str
    order: OrderCreate
    status: OrderStatus
    total: Decimal
    shipment_in_transit: bool = False


class InMemoryOrderRepository:
    """Store and manage orders in application memory."""

    def __init__(self) -> None:
        """Initialize the in-memory order storage."""
        self._orders: dict[str, StoredOrder] = {}
        self._next_order_number = 1001

    def create_order(self, order: OrderCreate) -> StoredOrder:
        """Create and store a new order."""
        order_id = f"ORD-{self._next_order_number}"
        self._next_order_number += 1

        total = sum(
            (item.qty * item.unit_price for item in order.items),
            Decimal("0.00"),
        )

        stored_order = StoredOrder(
            order_id=order_id,
            order=order,
            status="CREATED",
            total=total,
        )

        self._orders[order_id] = stored_order
        return stored_order

    def get_order(self, order_id: str) -> StoredOrder:
        """Retrieve an order by its ID."""
        if order_id not in self._orders:
            raise OrderNotFound(order_id)

        return self._orders[order_id]

    def list_orders(
        self,
        status: str | None = None,
        limit: int = 10,
        offset: int = 0,
    ) -> tuple[list[StoredOrder], int]:
        """Return filtered and paginated orders with the total count."""
        filtered_orders = list(self._orders.values())

        if status is not None:
            filtered_orders = [
                order for order in filtered_orders if order.status == status
            ]

        total_count = len(filtered_orders)
        paginated_orders = filtered_orders[offset : offset + limit]

        return paginated_orders, total_count

    def cancel_order(self, order_id: str) -> None:
        """Cancel an order unless its shipment is already in transit."""
        order = self.get_order(order_id)

        if order.shipment_in_transit:
            raise InvalidOrderState(
                "Cannot cancel an order with a shipment in transit."
            )

        order.status = "CANCELLED"

    def mark_in_transit(self, order_id: str) -> None:
        """Mark an order as having a shipment in transit."""
        order = self.get_order(order_id)
        order.shipment_in_transit = True
        order.status = "IN_TRANSIT"
