
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_profile
from app.schemas.cart import AddCartItemRequest, CartResponse, CartItemResponse
from app.services.cart_service import (
    add_dish_to_cart,
    get_cart,
    get_or_create_cart,
)

router = APIRouter(prefix="/cart", tags=["Cart"])


def serialize_cart(cart) -> CartResponse:
    items = []
    total = 0

    for item in cart.items:
        dish = item.dish

        if dish is None:
            continue

        subtotal = dish.price * item.quantity
        total += subtotal

        items.append(
            CartItemResponse(
                dish_id=dish.id,
                dish_name=dish.name,
                quantity=item.quantity,
                unit_price=dish.price,
                subtotal=subtotal,
            )
        )

    return CartResponse(
        cart_id=cart.id,
        status=cart.status,
        items=items,
        total_amount=total,
    )


@router.get("", response_model=CartResponse)
def view_cart(
    profile: dict = Depends(get_current_profile),
    db: Session = Depends(get_db),
):
    cart = get_cart(db, profile["session_id"])

    if cart is None:
        cart = get_or_create_cart(db, profile["session_id"])

    return serialize_cart(cart)


@router.post(
    "/items",
    response_model=CartResponse,
    status_code=status.HTTP_200_OK,
)
def add_cart_item(
    request: AddCartItemRequest,
    profile: dict = Depends(get_current_profile),
    db: Session = Depends(get_db),
):
    try:
        cart = add_dish_to_cart(
            db=db,
            profile=profile,
            dish_id=request.dish_id,
            quantity=request.quantity,
        )

        # Reload relationships for response serialization.
        cart = get_cart(db, profile["session_id"])

        return serialize_cart(cart)

    except ValueError as exc:
        message = str(exc)
        code = (
            status.HTTP_404_NOT_FOUND
            if message == "Dish not found."
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=code, detail=message)
