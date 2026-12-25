from sqlalchemy.orm import Session
from app.models import Restaurant, Dish
def search_restaurants(
    db: Session,
    city: str | None = None,
    cuisine: str | None = None,
    vegetarian: bool | None = None,
    jain: bool | None = None,
    eggetarian: bool | None = None,
    min_rating: float | None = None,
    max_price: int | None = None,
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
        dish_query = db.query(Dish).filter(
            Dish.restaurant_id == restaurant.id
        )
        if vegetarian:
            dish_query = dish_query.filter(Dish.veg_type == "veg")
        if eggetarian:
            dish_query = dish_query.filter(
                Dish.veg_type.in_(["veg", "egg"])
            )
        if jain:
            dish_query = dish_query.filter(Dish.jain_friendly.is_(True))
        matching_dishes = dish_query.count()
        if (vegetarian or jain or eggetarian) and matching_dishes == 0:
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
