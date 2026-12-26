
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


def validate_budget(
    cart: Cart,
    profile: dict,
    extra_amount: int = 0,
) -> None:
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
    """Validate and add one dish to the authenticated user's cart."""

    return add_dishes_to_cart(
        db=db,
        profile=profile,
        items=[{"dish_id": dish_id, "quantity": quantity}],
    )


def add_dishes_to_cart(
    db: Session,
    profile: dict,
    items: list[dict],
) -> Cart:
    """
    Validate and add multiple dishes in one database transaction.

    All dishes are validated before any cart item is changed.
    """

    if not isinstance(items, list) or not items:
        raise ValueError("At least one dish is required.")

    if len(items) > 20:
        raise ValueError("A maximum of 20 dishes can be added at once.")

    session_id = profile.get("session_id")

    if not isinstance(session_id, str) or not session_id:
        raise ValueError("A valid evaluation session is required.")

    # Combine repeated dish IDs and validate quantities.
    quantities = {}

    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Invalid cart item.")

        dish_id = item.get("dish_id")
        quantity = item.get("quantity", 1)

        if not isinstance(dish_id, str) or not dish_id:
            raise ValueError("A valid dish ID is required.")

        if type(quantity) is not int or not 1 <= quantity <= MAX_ITEM_QUANTITY:
            raise ValueError("Quantity must be between 1 and 50.")

        quantities[dish_id] = quantities.get(dish_id, 0) + quantity

        if quantities[dish_id] > MAX_ITEM_QUANTITY:
            raise ValueError(
                f"Maximum quantity per dish is {MAX_ITEM_QUANTITY}."
            )

    # Retrieve all requested dishes.
    dishes = (
        db.query(Dish)
        .options(joinedload(Dish.restaurant))
        .filter(Dish.id.in_(list(quantities)))
        .all()
    )

    dishes_by_id = {
        dish.id: dish
        for dish in dishes
    }

    missing_ids = set(quantities) - set(dishes_by_id)

    if missing_ids:
        raise ValueError(
            f"Dish not found: {', '.join(sorted(missing_ids))}."
        )

    # Validate every dish before modifying the cart.
    extra_amount = 0

    for dish_id, quantity in quantities.items():
        dish = dishes_by_id[dish_id]

        if type(dish.price) is not int or dish.price < 0:
            raise ValueError(
                f"Dish {dish_id} has an invalid price."
            )

        validate_dish_for_profile(dish, profile)

        extra_amount += dish.price * quantity

    cart = get_or_create_cart(db, session_id)

    try:
        existing_items = {
            item.dish_id: item
            for item in cart.items
        }

        # Check combined budget before changing anything.
        validate_budget(
            cart,
            profile,
            extra_amount=extra_amount,
        )

        # Apply all additions.
        for dish_id, quantity in quantities.items():
            existing_item = existing_items.get(dish_id)

            if existing_item:
                new_quantity = existing_item.quantity + quantity

                if new_quantity > MAX_ITEM_QUANTITY:
                    raise ValueError(
                        f"Maximum quantity per dish is "
                        f"{MAX_ITEM_QUANTITY}."
                    )

                existing_item.quantity = new_quantity

            else:
                cart.items.append(
                    CartItem(
                        dish_id=dish_id,
                        quantity=quantity,
                    )
                )

        # Commit all additions together.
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
        validate_budget(
            cart,
            profile,
            extra_amount=additional_amount,
        )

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
