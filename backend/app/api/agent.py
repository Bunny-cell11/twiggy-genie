
import logging
from typing import Literal

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.agent.agent import run_agent
from app.core.database import get_db
from app.core.security import get_current_profile
from app.services.order_service import place_order, cancel_order

from fastapi import Depends
from sqlalchemy.orm import Session


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agent", tags=["Genie Agent"])


class AgentChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class AgentConfirmationRequest(BaseModel):
    action: Literal["place_order", "cancel_order"]
    confirmed: bool
    confirmation_id: str | None = None
    tracking_id: str | None = None
    high_value_confirmation: bool = False


@router.post("/chat")
async def chat(
    request: AgentChatRequest,
    authorization: str | None = Header(default=None),
):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="A valid evaluation token is required.",
        )

    bearer_token = authorization.split(" ", 1)[1].strip()

    if not bearer_token:
        raise HTTPException(
            status_code=401,
            detail="A valid evaluation token is required.",
        )

    try:
        return await run_agent(
            message=request.message,
            bearer_token=bearer_token,
        )
    except Exception as exc:
        logger.exception("Genie agent request failed")
        raise HTTPException(
            status_code=502,
            detail="Genie could not complete the request. Check server logs.",
        ) from exc


@router.post("/confirm")
def confirm_action(
    request: AgentConfirmationRequest,
    profile: dict = Depends(get_current_profile),
    db: Session = Depends(get_db),
):
    """
    Execute a protected action only after explicit user approval.
    A declined confirmation never calls the order service.
    """

    if request.confirmed is not True:
        return {
            "status": "declined",
            "message": "No action was taken.",
        }

    try:
        if request.action == "place_order":
            if not request.confirmation_id:
                raise HTTPException(
                    status_code=400,
                    detail="A confirmation ID is required.",
                )

            order = place_order(
                db=db,
                profile=profile,
                confirmation_id=request.confirmation_id,
                explicit_confirmation=True,
                high_value_confirmation=(
                    request.high_value_confirmation
                ),
            )

            return {
                "status": "success",
                "action": "place_order",
                "order_id": order.id,
                "tracking_id": order.tracking_id,
                "order_status": order.status,
                "total_amount": order.total_amount,
                "message": "Your order has been placed successfully.",
            }

        if request.action == "cancel_order":
            if not request.tracking_id:
                raise HTTPException(
                    status_code=400,
                    detail="A tracking ID is required.",
                )

            order = cancel_order(
                db=db,
                profile=profile,
                tracking_id=request.tracking_id,
                explicit_confirmation=True,
            )

            return {
                "status": "success",
                "action": "cancel_order",
                "order_id": order.id,
                "tracking_id": order.tracking_id,
                "order_status": order.status,
                "message": "Your order has been cancelled successfully.",
            }

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except HTTPException:
        raise

    except Exception as exc:
        db.rollback()
        logger.exception("Genie confirmation failed")
        raise HTTPException(
            status_code=500,
            detail="The confirmation could not be processed.",
        ) from exc
