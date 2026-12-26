
from sqlalchemy.orm import Session

from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.services.guardrail_service import validate_dish_for_profile


def search_restaurants(
    db: Session,
    city: str | None = None,
    cuisine: str | None = None,
    vegetarian: bool | None = None,
    jain: bool | None = None,
    eggetarian: bool | None = None,
    min_rating: float | None = None,
    max_price: int | None = None,
    profile: dict | None = None,
):
    query = db.query(Restaurant)

    if city:
        query = query.filter(Restaurant.city.ilike(f"%{city}%"))

    if cuisine:
        query = query.filter(Restaurant.cuisine.ilike(f"%{cuisine}%"))

    query = query.filter(Restaurant.is_open.is_(True))

    if min_rating is not None:
        query = query.filter(Restaurant.rating >= min_rating)

    if max_price is not None:
        query = query.filter(Restaurant.price_band <= max_price)

    restaurants = query.all()
    results = []

    for restaurant in restaurants:
        dishes = db.query(Dish).filter(
            Dish.restaurant_id == restaurant.id
        ).all()

        if profile is not None:
            eligible_dishes = []

            for dish in dishes:
                try:
                    validate_dish_for_profile(dish, profile)
                    eligible_dishes.append(dish)
                except ValueError:
                    continue

            if not eligible_dishes:
                continue

        else:
            if vegetarian:
                dishes = [d for d in dishes if d.veg_type == "veg"]

            if eggetarian:
                dishes = [d for d in dishes if d.veg_type in {"veg", "egg"}]

            if jain:
                dishes = [
                    d for d in dishes
                    if d.veg_type == "veg" and d.jain_friendly
                ]

            if (vegetarian or jain or eggetarian) and not dishes:
                continue

        results.append(restaurant)

    return results


def get_restaurant_menu(db: Session, restaurant_id: str):
    restaurant = db.query(Restaurant).filter(
        Restaurant.id == restaurant_id
    ).first()

    if not restaurant:
        return None

    dishes = db.query(Dish).filter(
        Dish.restaurant_id == restaurant_id
    ).all()

    return {
        "restaurant": restaurant,
        "dishes": dishes,
    }
