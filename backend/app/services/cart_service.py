
from sqlalchemy.orm import Session, joinedload

from app.models.cart import Cart, CartItem
from app.models.dish import Dish
from app.services.guardrail_service import validate_dish_for_profile


MAX_ITEM_QUANTITY = 50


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

    return get_cart(db, session_id)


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


def calculate_cart_total(cart: Cart) -> int:
    """Calculate the current cart total."""

    return sum(
        item.dish.price * item.quantity
        for item in cart.items
        if item.dish is not None
    )


def validate_budget(cart: Cart, profile: dict, extra_amount: int = 0) -> None:
    """Reject cart changes that exceed the user's spending limit."""

    budget = profile.get("budget")

    if type(budget) is not int or budget <= 0:
        raise ValueError("A valid budget is required.")

    projected_total = calculate_cart_total(cart) + extra_amount

    if projected_total > budget:
        raise ValueError(
            f"This change exceeds your cart budget of ₹{budget}. "
            f"Your projected cart total would be ₹{projected_total}."
        )


def add_dish_to_cart(
    db: Session,
    profile: dict,
    dish_id: str,
    quantity: int = 1,
) -> Cart:
    """Validate and add a dish to the authenticated user's cart."""

    if type(quantity) is not int or not 1 <= quantity <= MAX_ITEM_QUANTITY:
        raise ValueError("Quantity must be between 1 and 50.")

    session_id = profile.get("session_id")

    if not isinstance(session_id, str) or not session_id:
        raise ValueError("A valid evaluation session is required.")

    dish = (
        db.query(Dish)
        .options(joinedload(Dish.restaurant))
        .filter(Dish.id == dish_id)
        .first()
    )

    if dish is None:
        raise ValueError("Dish not found.")

    if type(dish.price) is not int or dish.price < 0:
        raise ValueError("Dish has an invalid price.")

    validate_dish_for_profile(dish, profile)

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

        current_quantity = existing_item.quantity if existing_item else 0
        new_quantity = current_quantity + quantity

        if new_quantity > MAX_ITEM_QUANTITY:
            raise ValueError("Maximum quantity per dish is 50.")

        validate_budget(
            cart,
            profile,
            extra_amount=dish.price * quantity,
        )

        if existing_item:
            existing_item.quantity = new_quantity
        else:
            cart.items.append(
                CartItem(dish_id=dish_id, quantity=quantity)
            )

        db.commit()
        return get_cart(db, session_id)

    except Exception:
        db.rollback()
        raise


def update_cart_item_quantity(
    db: Session,
    profile: dict,
    dish_id: str,
    quantity: int,
) -> Cart:
    """Update the quantity of an existing cart item."""

    if type(quantity) is not int or not 1 <= quantity <= MAX_ITEM_QUANTITY:
        raise ValueError("Quantity must be between 1 and 50.")

    session_id = profile.get("session_id")
    cart = get_cart(db, session_id)

    if cart is None:
        raise ValueError("Cart not found.")

    item = next(
        (item for item in cart.items if item.dish_id == dish_id),
        None,
    )

    if item is None:
        raise ValueError("Cart item not found.")

    if item.dish is None:
        raise ValueError("Dish information is unavailable.")

    validate_dish_for_profile(item.dish, profile)

    additional_amount = item.dish.price * (quantity - item.quantity)

    try:
        validate_budget(cart, profile, extra_amount=additional_amount)
        item.quantity = quantity

        db.commit()
        return get_cart(db, session_id)

    except Exception:
        db.rollback()
        raise


def remove_cart_item(
    db: Session,
    session_id: str,
    dish_id: str,
) -> Cart:
    """Remove a dish from the authenticated user's cart."""

    cart = get_cart(db, session_id)

    if cart is None:
        raise ValueError("Cart not found.")

    item = next(
        (item for item in cart.items if item.dish_id == dish_id),
        None,
    )

    if item is None:
        raise ValueError("Cart item not found.")

    try:
        db.delete(item)
        db.commit()
        return get_cart(db, session_id)

    except Exception:
        db.rollback()
        raise
