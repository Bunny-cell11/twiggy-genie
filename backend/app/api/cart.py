
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_profile
from app.schemas.cart import (
    AddCartItemRequest,
    BatchAddCartItemsRequest,
    UpdateCartItemRequest,
    CartResponse,
    CartItemResponse,
)
from app.services.cart_service import (
    add_dish_to_cart,
    add_dishes_to_cart,
    get_cart,
    get_or_create_cart,
    update_cart_item_quantity,
    remove_cart_item,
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


def handle_cart_error(exc: ValueError):
    message = str(exc)

    if (
        message in {
            "Dish not found.",
            "Cart not found.",
            "Cart item not found.",
        }
        or message.startswith("Dish not found:")
    ):
        code = status.HTTP_404_NOT_FOUND
    else:
        code = status.HTTP_400_BAD_REQUEST

    raise HTTPException(
        status_code=code,
        detail=message,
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


@router.post("/items", response_model=CartResponse)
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

        return serialize_cart(cart)

    except ValueError as exc:
        handle_cart_error(exc)


@router.post("/items/batch", response_model=CartResponse)
def add_cart_items_batch(
    request: BatchAddCartItemsRequest,
    profile: dict = Depends(get_current_profile),
    db: Session = Depends(get_db),
):
    try:
        cart = add_dishes_to_cart(
            db=db,
            profile=profile,
            items=[
                item.model_dump()
                for item in request.items
            ],
        )

        return serialize_cart(cart)

    except ValueError as exc:
        handle_cart_error(exc)


@router.put("/items/{dish_id}", response_model=CartResponse)
def update_cart_item(
    dish_id: str,
    request: UpdateCartItemRequest,
    profile: dict = Depends(get_current_profile),
    db: Session = Depends(get_db),
):
    try:
        cart = update_cart_item_quantity(
            db=db,
            profile=profile,
            dish_id=dish_id,
            quantity=request.quantity,
        )

        return serialize_cart(cart)

    except ValueError as exc:
        handle_cart_error(exc)


@router.delete("/items/{dish_id}", response_model=CartResponse)
def delete_cart_item(
    dish_id: str,
    profile: dict = Depends(get_current_profile),
    db: Session = Depends(get_db),
):
    try:
        cart = remove_cart_item(
            db=db,
            session_id=profile["session_id"],
            dish_id=dish_id,
        )

        return serialize_cart(cart)

    except ValueError as exc:
        handle_cart_error(exc)
