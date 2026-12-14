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
    awb: str = ""
    shipment_in_transit: bool = False

    def __post_init__(self) -> None:
        """Default AWB to the order ID for backward compatibility."""
        if not self.awb:
            self.awb = self.order_id


class InMemoryOrderRepository:
    """Store and manage orders in application memory."""

    def __init__(self) -> None:
        """Initialize the in-memory order storage."""
        self._orders: dict[str, StoredOrder] = {}
        self._next_order_number = 1001
        self._processed_event_ids: set[str] = set()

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

    def get_order_by_awb(self, awb: str) -> StoredOrder:
        """Retrieve an order by its AWB/shipment identifier."""
        for order in self._orders.values():
            if order.awb == awb or order.order_id == awb:
                return order
        raise OrderNotFound(awb)

    def try_begin_event_processing(self, event_id: str) -> bool:
        """Reserve an event ID for processing.

        Returns True when the event is new and was reserved. Returns False when
        the event was already seen (duplicate).
        """
        if event_id in self._processed_event_ids:
            return False
        self._processed_event_ids.add(event_id)
        return True

    def update_order_status_by_awb(self, awb: str, status: OrderStatus) -> StoredOrder:
        """Update an order's shipment status using its AWB."""
        order = self.get_order_by_awb(awb)

        if status == "IN_TRANSIT":
            order.status = "IN_TRANSIT"
            order.shipment_in_transit = True
        elif status == "SHIPPED":
            order.status = "SHIPPED"
            order.shipment_in_transit = False
        elif status == "DELIVERED":
            order.status = "DELIVERED"
            order.shipment_in_transit = False
        elif status == "CANCELLED":
            # Preserve existing cancellation rules.
            if order.shipment_in_transit:
                raise InvalidOrderState(
                    "Cannot cancel an order with a shipment in transit."
                )
            order.status = "CANCELLED"
            order.shipment_in_transit = False
        elif status == "CREATED":
            order.status = "CREATED"
            order.shipment_in_transit = False

        return order

    def is_event_processed(self, event_id: str) -> bool:
        """Return True when a webhook event ID has already been processed."""
        return event_id in self._processed_event_ids

    def mark_event_processed(self, event_id: str) -> None:
        """Record a webhook event ID as processed."""
        self._processed_event_ids.add(event_id)
