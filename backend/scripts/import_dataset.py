import json
from pathlib import Path

from sqlalchemy import delete, select

from app.core.database import Base, engine, SessionLocal
from app.models import Restaurant, Dish


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATASET_DIR = (
    PROJECT_ROOT
    / "dataset"
    / "extracted"
    / "twiggy_genie_v1"
)


def load_json(filename):
    file_path = DATASET_DIR / filename

    if not file_path.exists():
        raise FileNotFoundError(
            f"Dataset file not found: {file_path}"
        )

    with file_path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, list):
        raise ValueError(f"{filename} must contain a JSON list")

    return data


def validate_dataset(restaurants, dishes):
    restaurant_ids = [r["id"] for r in restaurants]
    dish_ids = [d["id"] for d in dishes]

    if len(restaurant_ids) != len(set(restaurant_ids)):
        raise ValueError("Duplicate restaurant IDs found")

    if len(dish_ids) != len(set(dish_ids)):
        raise ValueError("Duplicate dish IDs found")

    restaurant_id_set = set(restaurant_ids)

    for dish in dishes:
        if dish["restaurant_id"] not in restaurant_id_set:
            raise ValueError(
                f"Unknown restaurant for dish: {dish['id']}"
            )

        if not isinstance(dish.get("allergens"), list):
            raise ValueError(
                f"Invalid allergens field: {dish['id']}"
            )

        if dish["veg_type"] not in {
            "veg", "nonveg", "egg"
        }:
            raise ValueError(
                f"Unknown veg_type: {dish['id']}"
            )

    return True


def import_dataset():
    print("Loading Twiggy Genie dataset...")

    restaurants = load_json("restaurants.json")
    dishes = load_json("dishes.json")

    print(f"Found {len(restaurants)} restaurants")
    print(f"Found {len(dishes)} dishes")

    validate_dataset(restaurants, dishes)

    print("Dataset validation successful.")

    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        # Replace previous dataset records.
        db.execute(delete(Dish))
        db.execute(delete(Restaurant))

        restaurant_objects = [
            Restaurant(**item)
            for item in restaurants
        ]

        dish_objects = [
            Dish(**item)
            for item in dishes
        ]

        db.add_all(restaurant_objects)
        db.flush()

        db.add_all(dish_objects)
        db.commit()

        restaurant_count = db.scalar(
            select(Restaurant).count()
        ) if False else db.query(Restaurant).count()

        dish_count = db.query(Dish).count()

        print("\nImport completed successfully!")
        print(f"Restaurants imported: {restaurant_count}")
        print(f"Dishes imported: {dish_count}")


if __name__ == "__main__":
    import_dataset()