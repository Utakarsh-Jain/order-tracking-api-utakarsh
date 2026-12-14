"""
Milestone: M2 - Pydantic Models and Validation
Author: Utakarsh Jain

Purpose:
Define and validate incoming order data using Pydantic models.
"""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

OrderStatus = Literal[
    "CREATED",
    "CANCELLED",
    "SHIPPED",
    "IN_TRANSIT",
    "DELIVERED",
]


class Address(BaseModel):
    """Represent and validate a customer's delivery address."""

    line1: str = Field(min_length=3, max_length=120)
    city: str = Field(min_length=2)
    pincode: str = Field(pattern=r"^[1-9][0-9]{5}$")


class OrderItem(BaseModel):
    """Represent an individual item included in an order."""

    sku: str
    qty: int = Field(gt=0, le=20)
    unit_price: Decimal = Field(gt=0, decimal_places=2)


class OrderCreate(BaseModel):
    """Validate customer details and order creation data."""

    customer_name: str = Field(min_length=2, max_length=60)
    phone: str = Field(pattern=r"^[6-9][0-9]{9}$")
    address: Address
    items: list[OrderItem] = Field(min_length=1)
    payment_mode: Literal["PREPAID", "COD"]
    cod_amount: Decimal | None = None

    @model_validator(mode="after")
    def validate_payment_amount(self) -> "OrderCreate":
        """Ensure COD amount matches the order total."""
        order_total = sum(
            (item.qty * item.unit_price for item in self.items),
            Decimal("0.00"),
        )

        if self.payment_mode == "COD":
            if self.cod_amount is None:
                raise ValueError("COD amount is required for COD orders.")

            if self.cod_amount != order_total:
                raise ValueError("COD amount must equal the total order amount.")

        elif self.cod_amount is not None:
            raise ValueError("COD amount must not be provided for PREPAID orders.")

        return self


class OrderSummary(BaseModel):
    """Represent the public summary of an order."""

    order_id: str
    status: OrderStatus
    total: Decimal


class OrderResponse(BaseModel):
    """Represent the public details returned for an order."""

    order_id: str
    customer_name: str
    phone: str
    address: Address
    items: list[OrderItem]
    payment_mode: Literal["PREPAID", "COD"]
    cod_amount: Decimal | None
    status: OrderStatus
    total: Decimal


class CourierTrackingResult(BaseModel):
    """Represent a successful courier tracking response."""

    courier: str
    status: str
    last_update: str


class CourierTrackingError(BaseModel):
    """Represent a failed courier tracking request."""

    courier: str
    reason: str


class TrackingResponse(BaseModel):
    """Represent combined tracking results from all couriers."""

    order_id: str
    results: list[CourierTrackingResult]
    errors: list[CourierTrackingError]
    partial: bool


class WebhookEvent(BaseModel):
    """Represent an inbound courier webhook event."""

    event_id: str = Field(min_length=1)
    awb: str = Field(min_length=1)
    status: OrderStatus
    occurred_at: str = Field(min_length=1)
