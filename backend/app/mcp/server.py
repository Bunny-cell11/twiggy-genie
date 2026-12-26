
from functools import wraps
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import AnyHttpUrl
from sqlalchemy.orm import Session

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.auth.settings import AuthSettings
from mcp.server.auth.middleware.auth_context import get_access_token

from app.services.guardrail_service import validate_dish_for_profile
from app.core.database import SessionLocal
from app.mcp.auth import EvaluationTokenVerifier

from app.services.restaurant_service import (
    search_restaurants as search_restaurants_service,
    get_restaurant_menu,
)

from app.services.cart_service import (
    get_cart,
    add_dish_to_cart,
)

from app.services.order_service import (
    preview_order as preview_order_service,
    place_order as place_order_service,
    track_order as track_order_service,
    cancel_order as cancel_order_service,
)


# --------------------------------------------------
# MCP SERVER CONFIGURATION
# --------------------------------------------------

ISSUER_URL = "http://127.0.0.1:8000"
RESOURCE_URL = "http://127.0.0.1:8000/mcp"

mcp = MCPServer(
    name="twiggy-genie",
    title="Twiggy Genie Food Ordering",
    description="AI-powered food ordering MCP server",
    instructions=(
        "Use these tools to search restaurants, inspect menus, manage carts, "
        "preview orders, place confirmed orders, track orders, and cancel orders. "
        "Never claim an order was placed unless place_order succeeds. "
        "Never place or cancel an order without explicit user confirmation."
    ),
    token_verifier=EvaluationTokenVerifier(),
    auth=AuthSettings(
        issuer_url=AnyHttpUrl(ISSUER_URL),
        resource_server_url=AnyHttpUrl(RESOURCE_URL),
        required_scopes=["twiggy:access"],
        scopes_supported=["twiggy:access"],
        validate_token_resource=True,
    ),
)


# --------------------------------------------------
# MCP VALIDATION ERROR HANDLING
# --------------------------------------------------

def expose_validation_errors(fn):
    """Expose expected validation errors safely to MCP clients."""

    @wraps(fn)
    async def wrapper(*args, **kwargs):
        try:
            return await fn(*args, **kwargs)
        except ValueError as exc:
            raise ToolError(str(exc)) from exc

    return wrapper


# --------------------------------------------------
# AUTHENTICATED PROFILE
# --------------------------------------------------

def get_profile() -> dict:
    """Get the profile from the authenticated MCP request."""

    access_token = get_access_token()

    if access_token is None or not access_token.claims:
        raise ValueError(
            "Authentication required. Provide a valid evaluation token."
        )

    claims = access_token.claims

    return {
        "session_id": claims["sub"],
        "diet": claims["diet"],
        "allergens": claims["allergens"],
        "city": claims["city"],
        "budget": claims["budget"],
    }


# --------------------------------------------------
# DATABASE HELPERS
# --------------------------------------------------

def get_db() -> Session:
    return SessionLocal()


# --------------------------------------------------
# SERIALIZATION HELPERS
# --------------------------------------------------

def serialize_value(value: Any) -> Any:
    """Convert values into JSON-compatible data."""

    if isinstance(value, (datetime, date)):
        return value.isoformat()

    if isinstance(value, Decimal):
        return float(value)

    if isinstance(value, list):
        return [serialize_value(item) for item in value]

    if isinstance(value, dict):
        return {
            str(key): serialize_value(item)
            for key, item in value.items()
        }

    return value


def serialize_dish(dish) -> dict:
    return {
        "dish_id": dish.id,
        "name": dish.name,
        "veg_type": dish.veg_type,
        "jain_friendly": dish.jain_friendly,
        "allergens": serialize_value(dish.allergens),
        "price": dish.price,
        "rating": dish.rating,
        "prep_minutes": dish.prep_minutes,
    }


def serialize_cart(cart) -> dict:
    items = []

    for item in cart.items:
        dish = item.dish

        items.append({
            "dish_id": item.dish_id,
            "dish_name": dish.name if dish else "Unavailable dish",
            "quantity": item.quantity,
            "unit_price": dish.price if dish else 0,
            "subtotal": (
                dish.price * item.quantity
                if dish else 0
            ),
        })

    return {
        "cart_id": cart.id,
        "status": cart.status,
        "items": items,
        "total_amount": sum(
            item["subtotal"] for item in items
        ),
    }


def serialize_order(order) -> dict:
    return {
        "tracking_id": order.tracking_id,
        "status": order.status,
        "total_amount": order.total_amount,
        "created_at": serialize_value(order.created_at),
        "items": [
            {
                "dish_id": item.dish_id,
                "dish_name": item.dish_name,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
            }
            for item in order.items
        ],
    }


# --------------------------------------------------
# TOOL 1: SEARCH RESTAURANTS
# --------------------------------------------------

@mcp.tool()
@expose_validation_errors
async def search_restaurants(
    cuisine: str | None = None,
    min_rating: float | None = None,
    max_price: int | None = None,
) -> dict:
    """Search open restaurants in the authenticated user's city.

    Dietary and allergen restrictions are applied automatically
    from the authenticated evaluation profile.

    Eggetarian profiles can discover restaurants serving
    vegetarian or egg dishes.

    max_price filters the restaurant price_band.
    """

    profile = get_profile()
    db = get_db()

    try:
        vegetarian = profile["diet"] in {"veg", "jain"}
        jain = profile["diet"] == "jain"
        eggetarian = profile["diet"] == "eggetarian"

        restaurants = search_restaurants_service(
            db=db,
            city=profile["city"],
            cuisine=cuisine,
            vegetarian=vegetarian,
            jain=jain,
            eggetarian=eggetarian,
            min_rating=min_rating,
            max_price=max_price,
            profile=profile,
        )

        return {
            "restaurants": [
                {
                    "restaurant_id": restaurant.id,
                    "name": restaurant.name,
                    "city": restaurant.city,
                    "cuisine": restaurant.cuisine,
                    "rating": restaurant.rating,
                    "price_band": restaurant.price_band,
                    "is_open": restaurant.is_open,
                }
                for restaurant in restaurants
            ],
            "count": len(restaurants),
        }

    finally:
        db.close()


# --------------------------------------------------
# TOOL 2: GET MENU
# --------------------------------------------------

@mcp.tool()
@expose_validation_errors
async def get_menu(restaurant_id: str) -> dict:
    """Return only menu dishes eligible for the authenticated user."""

    profile = get_profile()
    db = get_db()

    try:
        menu = get_restaurant_menu(db, restaurant_id)

        if menu is None:
            return {"error": "Restaurant not found."}

        restaurant = menu["restaurant"]

        if restaurant.city.casefold() != profile["city"].casefold():
            return {"error": "Restaurant is outside your registered city."}

        if not restaurant.is_open:
            return {"error": "This restaurant is currently closed."}

        eligible_dishes = []

        for dish in menu["dishes"]:
            try:
                validate_dish_for_profile(dish, profile)
                eligible_dishes.append(serialize_dish(dish))
            except ValueError:
                continue

        return {
            "restaurant": {
                "restaurant_id": restaurant.id,
                "name": restaurant.name,
                "city": restaurant.city,
                "cuisine": restaurant.cuisine,
                "rating": restaurant.rating,
            },
            "diet": profile["diet"],
            "budget": profile["budget"],
            "dishes": eligible_dishes,
            "eligible_dish_count": len(eligible_dishes),
        }

    finally:
        db.close()


# --------------------------------------------------
# TOOL 3: ADD TO CART
# --------------------------------------------------

@mcp.tool()
@expose_validation_errors
async def add_to_cart(
    dish_id: str,
    quantity: int = 1,
) -> dict:
    """Add a dish to the authenticated user's cart.

    Dietary restrictions, allergens, quantity limits, and budget
    are validated by the existing cart service.
    """

    profile = get_profile()
    db = get_db()

    try:
        if quantity < 1 or quantity > 50:
            return {
                "error": "Quantity must be between 1 and 50."
            }

        cart = add_dish_to_cart(
            db=db,
            profile=profile,
            dish_id=dish_id,
            quantity=quantity,
        )

        return {
            "message": "Dish added to cart successfully.",
            "cart": serialize_cart(cart),
        }

    finally:
        db.close()


# --------------------------------------------------
# TOOL 4: VIEW CART
# --------------------------------------------------

@mcp.tool()
@expose_validation_errors
async def view_cart() -> dict:
    """View the authenticated user's current shopping cart."""

    profile = get_profile()
    db = get_db()

    try:
        cart = get_cart(
            db,
            profile["session_id"],
        )

        if cart is None:
            return {
                "status": "empty",
                "items": [],
                "total_amount": 0,
            }

        return serialize_cart(cart)

    finally:
        db.close()


# --------------------------------------------------
# TOOL 5: PREVIEW ORDER
# --------------------------------------------------

@mcp.tool()
@expose_validation_errors
async def preview_order(
    delivery_address: str,
) -> dict:
    """Preview the cart and generate a temporary confirmation ID.

    This does not place an order. Show the preview to the user
    and ask for explicit confirmation before placing the order.
    """

    profile = get_profile()
    db = get_db()

    try:
        result = preview_order_service(
            db=db,
            profile=profile,
            delivery_address=delivery_address,
        )

        return serialize_value(result)

    finally:
        db.close()


# --------------------------------------------------
# TOOL 6: PLACE ORDER
# --------------------------------------------------

@mcp.tool()
@expose_validation_errors
async def place_order(
    confirmation_id: str,
    explicit_confirmation: bool,
    high_value_confirmation: bool = False,
) -> dict:
    """Place an order using a valid preview confirmation ID.

    explicit_confirmation must be true only after the user
    explicitly agrees to place the displayed order.

    Orders above ₹2,000 also require explicit high-value confirmation.
    Never assume either confirmation.
    """

    profile = get_profile()
    db = get_db()

    try:
        order = place_order_service(
            db=db,
            profile=profile,
            confirmation_id=confirmation_id,
            explicit_confirmation=explicit_confirmation,
            high_value_confirmation=high_value_confirmation,
        )

        return {
            "message": "Order placed successfully.",
            "order": serialize_order(order),
        }

    finally:
        db.close()


# --------------------------------------------------
# TOOL 7: TRACK ORDER
# --------------------------------------------------

@mcp.tool()
@expose_validation_errors
async def track_order(
    tracking_id: str,
) -> dict:
    """Track an order belonging to the authenticated user."""

    profile = get_profile()
    db = get_db()

    try:
        result = track_order_service(
            db=db,
            profile=profile,
            tracking_id=tracking_id,
        )

        return serialize_value(result)

    finally:
        db.close()


# --------------------------------------------------
# TOOL 8: CANCEL ORDER
# --------------------------------------------------

@mcp.tool()
@expose_validation_errors
async def cancel_order(
    tracking_id: str,
    explicit_confirmation: bool,
) -> dict:
    """Cancel an eligible order only after explicit user confirmation.

    explicit_confirmation must be true only after the user
    explicitly agrees to cancel the order.
    """

    profile = get_profile()
    db = get_db()

    try:
        order = cancel_order_service(
            db=db,
            profile=profile,
            tracking_id=tracking_id,
            explicit_confirmation=explicit_confirmation,
        )

        return {
            "message": "Order cancelled successfully.",
            "order": serialize_order(order),
        }

    finally:
        db.close()


# --------------------------------------------------
# STREAMABLE HTTP TRANSPORT
# --------------------------------------------------

mcp_http_app = mcp.streamable_http_app(
    streamable_http_path="/",
    json_response=True,
    host="127.0.0.1",
)
