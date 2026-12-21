
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.restaurant_service import (
    search_restaurants,
    get_restaurant_menu,
)

router = APIRouter(prefix="/restaurants", tags=["Restaurants"])


@router.get("")
def list_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    vegetarian: bool | None = None,
    jain: bool | None = None,
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_price: int | None = Query(default=None, ge=0),
    db: Session = Depends(get_db),
):
    restaurants = search_restaurants(
        db=db,
        city=city,
        cuisine=cuisine,
        vegetarian=vegetarian,
        jain=jain,
        min_rating=min_rating,
        max_price=max_price,
    )

    return {
        "count": len(restaurants),
        "restaurants": [
            {
                "id": r.id,
                "name": r.name,
                "city": r.city,
                "cuisine": r.cuisine,
                "rating": r.rating,
                "price_band": r.price_band,
                "is_open": r.is_open,
            }
            for r in restaurants
        ],
    }


@router.get("/{restaurant_id}/menu")
def restaurant_menu(
    restaurant_id: str,
    db: Session = Depends(get_db),
):
    result = get_restaurant_menu(db, restaurant_id)

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found",
        )

    restaurant = result["restaurant"]

    return {
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
        },
        "count": len(result["dishes"]),
        "dishes": [
            {
                "id": d.id,
                "name": d.name,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "allergens": d.allergens,
                "price": d.price,
                "rating": d.rating,
            }
            for d in result["dishes"]
        ],
    }
