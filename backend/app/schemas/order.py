from datetime import datetime

from pydantic import BaseModel, Field


class OrderPreviewRequest(BaseModel):
    delivery_address: str = Field(min_length=5, max_length=300)


class OrderPreviewItem(BaseModel):
    dish_id: str
    dish_name: str
    restaurant_name: str
    quantity: int
    unit_price: int
    subtotal: int


class OrderPreviewResponse(BaseModel):
    confirmation_id: str
    expires_at: str
    currency: str = "INR"
    delivery_address: str
    items: list[OrderPreviewItem]
    total_amount: int
    requires_high_value_confirmation: bool
    message: str


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=36, max_length=36)
    explicit_confirmation: bool
    high_value_confirmation: bool = False


class PlaceOrderResponse(BaseModel):
    order_id: str
    tracking_id: str
    status: str
    total_amount: int
    message: str


class TrackOrderItem(BaseModel):
    dish_name: str
    quantity: int
    unit_price: int
    subtotal: int


class TrackOrderResponse(BaseModel):
    order_id: str
    tracking_id: str
    status: str
    total_amount: int
    currency: str = "INR"
    created_at: datetime
    items: list[TrackOrderItem]


class CancelOrderRequest(BaseModel):
    tracking_id: str = Field(min_length=36, max_length=36)
    explicit_confirmation: bool


class CancelOrderResponse(BaseModel):
    order_id: str
    tracking_id: str
    status: str
    message: str