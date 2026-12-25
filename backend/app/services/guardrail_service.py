from app.models.dish import Dish
ALLERGEN_ALIASES = {
    "peanuts": "peanut",
    "peanut": "peanut",
}
def normalize_values(values: list[str]) -> set[str]:
    """Normalize values and known allergen aliases."""
    normalized = set()
    for value in values:
        if not isinstance(value, str) or not value.strip():
            continue
        cleaned = value.strip().casefold()
        normalized.add(ALLERGEN_ALIASES.get(cleaned, cleaned))
    return normalized
def validate_dish_for_profile(dish: Dish, profile: dict) -> None:
    """
    Validate a dish against dietary preferences, allergens, and city.
    Raises ValueError when a dish is unsuitable.
    """
    diet = profile.get("diet")
    user_allergens = normalize_values(profile.get("allergens", []))
    dish_type = (dish.veg_type or "").strip().casefold()
    dish_allergens = normalize_values(dish.allergens or [])
    # Dietary restrictions
    if diet == "veg" and dish_type != "veg":
        raise ValueError("This dish does not meet vegetarian requirements.")
    if diet == "jain":
        if dish_type != "veg" or not dish.jain_friendly:
            raise ValueError("This dish does not meet Jain dietary requirements.")
    if diet == "eggetarian" and dish_type not in {"veg", "egg"}:
        raise ValueError("This dish does not meet eggetarian requirements.")
    if diet == "nonveg" and dish_type not in {"veg", "egg", "nonveg"}:
        raise ValueError("This dish has an unsupported dietary classification.")
    if diet not in {"veg", "jain", "eggetarian", "nonveg"}:
        raise ValueError("Invalid dietary profile.")
    # Allergen restrictions
    matching_allergens = user_allergens.intersection(dish_allergens)
    if matching_allergens:
        raise ValueError(
            "This dish contains one or more allergens in your profile: "
            + ", ".join(sorted(matching_allergens))
        )
    # City restriction
    restaurant = dish.restaurant
    if restaurant is None:
        raise ValueError("Restaurant information is unavailable.")
    profile_city = (profile.get("city") or "").strip().casefold()
    restaurant_city = (restaurant.city or "").strip().casefold()
    if not profile_city or restaurant_city != profile_city:
        raise ValueError("This restaurant is outside your selected city.")
