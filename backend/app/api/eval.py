
from datetime import datetime, timedelta, timezone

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

    payload = {
        "diet": profile.diet,
        "allergens": profile.allergens,
        "city": profile.city.strip(),
        "budget": profile.budget,
        "iat": now,
        "exp": now + timedelta(minutes=TOKEN_EXPIRE_MINUTES),
    }

    token = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

    return {"token": token}
