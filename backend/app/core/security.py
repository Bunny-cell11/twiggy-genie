from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from app.core.config import SECRET_KEY, ALGORITHM

bearer_scheme = HTTPBearer()


def get_current_profile(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
):
    token = credentials.credentials

    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM],
        )

        session_id = payload.get("sub")
        diet = payload.get("diet")
        allergens = payload.get("allergens")
        city = payload.get("city")
        budget = payload.get("budget")

        if (
            not isinstance(session_id, str)
            or not session_id
            or diet not in {"veg", "jain", "eggetarian", "nonveg"}
            or not isinstance(allergens, list)
            or not all(isinstance(item, str) for item in allergens)
            or not isinstance(city, str)
            or not city.strip()
            or type(budget) is not int
            or budget <= 0
        ):
            raise JWTError("Invalid evaluation profile")

        return {
            "session_id": session_id,
            "diet": diet,
            "allergens": allergens,
            "city": city,
            "budget": budget,
        }

    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired evaluation token",
            headers={"WWW-Authenticate": "Bearer"},
        )