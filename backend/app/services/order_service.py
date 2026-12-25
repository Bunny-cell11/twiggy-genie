
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy.orm import Session, joinedload

from app.models.cart import Cart, CartItem
from app.models.order import Order, OrderItem
from app.models.order_confirmation import OrderConfirmation

from app.services.cart_service import calculate_cart_total, get_cart
from app.services.guardrail_service import validate_dish_for_profile


CONFIRMATION_EXPIRY_MINUTES = 10
HIGH_VALUE_THRESHOLD = 2000


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_aware_utc(value: datetime) -> datetime:
    """Normalize SQLite or database timestamps to aware UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _build_cart_snapshot(
    cart: Cart,
    profile: dict,
    delivery_address: str,
) -> list[dict]:
    """Build a stable snapshot after revalidating every cart item."""
    snapshot = []

    for item in cart.items:
        dish = item.dish

        if dish is None:
            raise ValueError("A dish in your cart is no longer available.")

        validate_dish_for_profile(dish, profile)

        if type(dish.price) is not int or dish.price < 0:
            raise ValueError(f"Invalid price for {dish.name}.")

        restaurant = dish.restaurant

        if restaurant is None:
            raise ValueError(
                f"Restaurant information is unavailable for {dish.name}."
            )

        snapshot.append({
            "dish_id": dish.id,
            "dish_name": dish.name,
            "restaurant_name": restaurant.name,
            "quantity": item.quantity,
            "unit_price": dish.price,
            "subtotal": dish.price * item.quantity,
            "delivery_address": delivery_address,
        })

    if not snapshot:
        raise ValueError(
            "Your cart is empty. Add items before previewing an order."
        )

    return snapshot


def preview_order(
    db: Session,
    profile: dict,
    delivery_address: str,
) -> dict:
    """Create a time-limited confirmation for the current cart."""

    session_id = profile.get("session_id")

    if not isinstance(session_id, str) or not session_id:
        raise ValueError("A valid evaluation session is required.")

    address = delivery_address.strip()

    if len(address) < 5:
        raise ValueError("Please provide a valid delivery address.")

    cart = get_cart(db, session_id)

    if cart is None:
        raise ValueError(
            "Your cart is empty. Add items before previewing an order."
        )

    snapshot = _build_cart_snapshot(cart, profile, address)
    total_amount = sum(item["subtotal"] for item in snapshot)

    budget = profile.get("budget")

    if type(budget) is not int or budget <= 0:
        raise ValueError("A valid spending budget is required.")

    if total_amount > budget:
        raise ValueError(
            f"Your order total of ₹{total_amount} exceeds "
            f"your budget of ₹{budget}."
        )

    now = _utc_now()
    confirmation_id = str(uuid4())
    expires_at = now + timedelta(minutes=CONFIRMATION_EXPIRY_MINUTES)

    confirmation = OrderConfirmation(
        confirmation_id=confirmation_id,
        session_id=session_id,
        cart_id=cart.id,
        cart_snapshot={
            "items": snapshot,
            "delivery_address": address,
        },
        total_amount=total_amount,
        status="pending",
        created_at=now,
        expires_at=expires_at,
    )

    try:
        db.add(confirmation)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "confirmation_id": confirmation_id,
        "expires_at": expires_at.isoformat(),
        "currency": "INR",
        "items": snapshot,
        "total_amount": total_amount,
        "requires_high_value_confirmation": (
            total_amount > HIGH_VALUE_THRESHOLD
        ),
        "message": (
            "This order requires additional high-value confirmation."
            if total_amount > HIGH_VALUE_THRESHOLD
            else "Review your order and explicitly confirm before placing it."
        ),
    }


def place_order(
    db: Session,
    profile: dict,
    confirmation_id: str,
    explicit_confirmation: bool,
    high_value_confirmation: bool = False,
) -> Order:
    """Place an order only after validating its pending confirmation."""

    if explicit_confirmation is not True:
        raise ValueError(
            "Explicit user confirmation is required before placing an order."
        )

    session_id = profile.get("session_id")

    if not isinstance(session_id, str) or not session_id:
        raise ValueError("A valid evaluation session is required.")

    confirmation = (
        db.query(OrderConfirmation)
        .filter(
            OrderConfirmation.confirmation_id == confirmation_id
        )
        .with_for_update()
        .first()
    )

    if confirmation is None:
        raise ValueError("Confirmation ID is invalid.")

    if confirmation.session_id != session_id:
        raise ValueError("This confirmation does not belong to your session.")

    if confirmation.status != "pending":
        raise ValueError(
            "This confirmation has already been used or cancelled."
        )

    now = _utc_now()

    if _as_aware_utc(confirmation.expires_at) <= now:
        confirmation.status = "expired"
        db.commit()
        raise ValueError(
            "Your confirmation has expired. Please preview your order again."
        )

    if (
        confirmation.total_amount > HIGH_VALUE_THRESHOLD
        and high_value_confirmation is not True
    ):
        raise ValueError(
            "This order exceeds ₹2,000. Additional explicit "
            "high-value confirmation is required."
        )

    cart = (
        db.query(Cart)
        .options(joinedload(Cart.items).joinedload(CartItem.dish))
        .filter(
            Cart.id == confirmation.cart_id,
            Cart.session_id == session_id,
            Cart.status == "active",
        )
        .first()
    )

    if cart is None:
        raise ValueError(
            "The original cart is no longer available. Please preview again."
        )

    saved_snapshot = confirmation.cart_snapshot

    if not isinstance(saved_snapshot, dict):
        raise ValueError("The saved order preview is invalid.")

    saved_items = saved_snapshot.get("items")
    delivery_address = saved_snapshot.get("delivery_address")

    if not isinstance(saved_items, list) or not isinstance(
        delivery_address, str
    ):
        raise ValueError("The saved order preview is incomplete.")

    current_snapshot = _build_cart_snapshot(
        cart, profile, delivery_address
    )
    current_total = calculate_cart_total(cart)

    if (
        current_snapshot != saved_items
        or current_total != confirmation.total_amount
    ):
        raise ValueError(
            "Your cart changed after preview. Please preview your order again."
        )

    budget = profile.get("budget")

    if type(budget) is not int or current_total > budget:
        raise ValueError("Your order exceeds the current session budget.")

    try:
        order = Order(
            tracking_id=str(uuid4()),
            session_id=session_id,
            status="placed",
            total_amount=current_total,
        )

        db.add(order)
        db.flush()

        for item in current_snapshot:
            db.add(
                OrderItem(
                    order_id=order.id,
                    dish_id=item["dish_id"],
                    dish_name=item["dish_name"],
                    quantity=item["quantity"],
                    unit_price=item["unit_price"],
                )
            )

        confirmation.status = "consumed"
        confirmation.consumed_at = now
        confirmation.order_id = order.id
        cart.status = "ordered"

        db.commit()
        db.refresh(order)

        return order

    except Exception:
        db.rollback()
        raise


def track_order(
    db: Session,
    profile: dict,
    tracking_id: str,
) -> dict:
    """Retrieve an order belonging to the authenticated session."""

    session_id = profile.get("session_id")

    if not isinstance(session_id, str) or not session_id:
        raise ValueError("A valid evaluation session is required.")

    order = (
        db.query(Order)
        .options(joinedload(Order.items))
        .filter(
            Order.tracking_id == tracking_id,
            Order.session_id == session_id,
        )
        .first()
    )

    if order is None:
        raise ValueError(
            "Order not found. Check the tracking ID and try again."
        )

    return {
        "order_id": order.id,
        "tracking_id": order.tracking_id,
        "status": order.status,
        "total_amount": order.total_amount,
        "currency": "INR",
        "created_at": order.created_at,
        "items": [
            {
                "dish_name": item.dish_name,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "subtotal": item.quantity * item.unit_price,
            }
            for item in order.items
        ],
    }


def cancel_order(
    db: Session,
    profile: dict,
    tracking_id: str,
    explicit_confirmation: bool,
) -> Order:
    """Cancel an order after explicit confirmation and ownership checks."""

    if explicit_confirmation is not True:
        raise ValueError(
            "Explicit user confirmation is required before cancelling an order."
        )

    session_id = profile.get("session_id")

    if not isinstance(session_id, str) or not session_id:
        raise ValueError("A valid evaluation session is required.")

    order = (
        db.query(Order)
        .filter(
            Order.tracking_id == tracking_id,
            Order.session_id == session_id,
        )
        .with_for_update()
        .first()
    )

    if order is None:
        raise ValueError(
            "Order not found. Check the tracking ID and try again."
        )

    if order.status == "cancelled":
        raise ValueError("This order has already been cancelled.")

    if order.status != "placed":
        raise ValueError(
            f"This order cannot be cancelled because its status is "
            f"'{order.status}'."
        )

    try:
        order.status = "cancelled"
        order.updated_at = _utc_now()

        db.commit()
        db.refresh(order)

        return order

    except Exception:
        db.rollback()
        raise
