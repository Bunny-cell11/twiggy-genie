
from pydantic import BaseModel, ConfigDict, Field


class AddCartItemRequest(BaseModel):
    dish_id: str = Field(min_length=1, max_length=20)
    quantity: int = Field(default=1, ge=1, le=50)


class BatchAddCartItemsRequest(BaseModel):
    items: list[AddCartItemRequest] = Field(
        min_length=1,
        max_length=20,
    )


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(ge=1, le=50)


class CartItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    dish_id: str
    dish_name: str
    quantity: int
    unit_price: int
    subtotal: int


class CartResponse(BaseModel):
    cart_id: str | None
    status: str
    items: list[CartItemResponse]
    total_amount: int
