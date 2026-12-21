from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter
from jose import jwt

from app.core.config import (
    SECRET_KEY,
    ALGORITHM,
    TOKEN_EXPIRE_MINUTES,
)
from app.schemas.eval import EvalProfile, EvalTokenResponse

router = APIRouter(prefix="/eval", tags=["Evaluation"])


@router.post("/token", response_model=EvalTokenResponse)
def create_eval_token(profile: EvalProfile):
    now = datetime.now(timezone.utc)
    session_id = str(uuid4())

    normalized_allergens = list(
        dict.fromkeys(
            allergen.strip().casefold()
            for allergen in profile.allergens
            if allergen.strip()
        )
    )

    payload = {
        "sub": session_id,
        "diet": profile.diet,
        "allergens": normalized_allergens,
        "city": profile.city.strip(),
        "budget": profile.budget,
        "iat": now,
        "exp": now + timedelta(minutes=TOKEN_EXPIRE_MINUTES),
    }

    token = jwt.encode(
        payload,
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    return {"token": token}