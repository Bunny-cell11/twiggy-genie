
from sqlalchemy.orm import Session, joinedload

from app.models.cart import Cart, CartItem
from app.models.dish import Dish
from app.services.guardrail_service import validate_dish_for_profile


def get_or_create_cart(db: Session, session_id: str) -> Cart:
    """Return the active cart belonging to this evaluation session."""

    cart = (
        db.query(Cart)
        .options(joinedload(Cart.items).joinedload(CartItem.dish))
        .filter(
            Cart.session_id == session_id,
            Cart.status == "active",
        )
        .first()
    )

    if cart:
        return cart

    cart = Cart(session_id=session_id, status="active")
    db.add(cart)
    db.commit()
    db.refresh(cart)

    return cart


def add_dish_to_cart(
    db: Session,
    profile: dict,
    dish_id: str,
    quantity: int = 1,
) -> Cart:
    """Validate and add a dish to the authenticated user's cart."""

    if type(quantity) is not int or quantity <= 0:
        raise ValueError("Quantity must be a positive integer.")

    session_id = profile.get("session_id")

    if not isinstance(session_id, str) or not session_id:
        raise ValueError("A valid evaluation session is required.")

    # Find the requested dish and its restaurant.
    dish = (
        db.query(Dish)
        .options(joinedload(Dish.restaurant))
        .filter(Dish.id == dish_id)
        .first()
    )

    if dish is None:
        raise ValueError("Dish not found.")

    # Enforce dietary, allergen, and city restrictions.
    validate_dish_for_profile(dish, profile)

    # Retrieve only this session's active cart.
    cart = get_or_create_cart(db, session_id)

    try:
        existing_item = (
            db.query(CartItem)
            .filter(
                CartItem.cart_id == cart.id,
                CartItem.dish_id == dish_id,
            )
            .first()
        )

        if existing_item:
            existing_item.quantity += quantity
        else:
            cart.items.append(
                CartItem(dish_id=dish_id, quantity=quantity)
            )

        db.commit()
        db.refresh(cart)

        return cart

    except Exception:
        db.rollback()
        raise


def get_cart(db: Session, session_id: str) -> Cart | None:
    """Retrieve the active cart for one evaluation session."""

    return (
        db.query(Cart)
        .options(joinedload(Cart.items).joinedload(CartItem.dish))
        .filter(
            Cart.session_id == session_id,
            Cart.status == "active",
        )
        .first()
    )
