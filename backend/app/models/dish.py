from sqlalchemy import (
    String,
    Integer,
    Float,
    Boolean,
    ForeignKey,
    JSON
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Dish(Base):
    __tablename__ = "dishes"

    id: Mapped[str] = mapped_column(
        String(20),
        primary_key=True
    )

    restaurant_id: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("restaurants.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
        index=True
    )

    veg_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        index=True
    )

    jain_friendly: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False
    )

    spice_level: Mapped[int] = mapped_column(Integer)

    allergens: Mapped[list] = mapped_column(
        JSON,
        default=list,
        nullable=False
    )

    price: Mapped[int] = mapped_column(Integer)

    prep_minutes: Mapped[int] = mapped_column(Integer)

    rating: Mapped[float] = mapped_column(Float)

    restaurant = relationship(
        "Restaurant",
        back_populates="dishes"
    )