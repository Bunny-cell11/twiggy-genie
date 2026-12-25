from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_profile

from app.schemas.order import (
    OrderPreviewRequest,
    OrderPreviewResponse,
    PlaceOrderRequest,
    PlaceOrderResponse,
    TrackOrderResponse,
    CancelOrderRequest,
    CancelOrderResponse,
)

from app.services.order_service import (
    preview_order,
    place_order,
    track_order,
    cancel_order,
)


router = APIRouter(prefix="/orders", tags=["Orders"])


@router.post("/preview", response_model=OrderPreviewResponse)
def preview_order_endpoint(
    request: OrderPreviewRequest,
    profile: dict = Depends(get_current_profile),
    db: Session = Depends(get_db),
):
    try:
        return preview_order(
            db=db,
            profile=profile,
            delivery_address=request.delivery_address,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post("/place", response_model=PlaceOrderResponse)
def place_order_endpoint(
    request: PlaceOrderRequest,
    profile: dict = Depends(get_current_profile),
    db: Session = Depends(get_db),
):
    try:
        order = place_order(
            db=db,
            profile=profile,
            confirmation_id=request.confirmation_id,
            explicit_confirmation=request.explicit_confirmation,
            high_value_confirmation=request.high_value_confirmation,
        )

        return {
            "order_id": order.id,
            "tracking_id": order.tracking_id,
            "status": order.status,
            "total_amount": order.total_amount,
            "message": "Your order has been placed successfully.",
        }

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get("/track/{tracking_id}", response_model=TrackOrderResponse)
def track_order_endpoint(
    tracking_id: str,
    profile: dict = Depends(get_current_profile),
    db: Session = Depends(get_db),
):
    try:
        return track_order(
            db=db,
            profile=profile,
            tracking_id=tracking_id,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post("/cancel", response_model=CancelOrderResponse)
def cancel_order_endpoint(
    request: CancelOrderRequest,
    profile: dict = Depends(get_current_profile),
    db: Session = Depends(get_db),
):
    try:
        order = cancel_order(
            db=db,
            profile=profile,
            tracking_id=request.tracking_id,
            explicit_confirmation=request.explicit_confirmation,
        )

        return {
            "order_id": order.id,
            "tracking_id": order.tracking_id,
            "status": order.status,
            "message": "Your order has been cancelled successfully.",
        }

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc