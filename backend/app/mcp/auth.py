
import time

from jose import JWTError, jwt
from mcp.server.auth.provider import AccessToken, TokenVerifier

from app.core.config import SECRET_KEY, ALGORITHM


MCP_RESOURCE_URL = "http://127.0.0.1:8000/mcp"


class EvaluationTokenVerifier(TokenVerifier):
    """Verify Twiggy Genie evaluation JWTs."""

    async def verify_token(self, token: str) -> AccessToken | None:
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
            expires_at = payload.get("exp")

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
                or not isinstance(expires_at, (int, float))
                or expires_at <= time.time()
            ):
                return None

            return AccessToken(
                token=token,
                client_id="twiggy-genie-evaluation",
                scopes=["twiggy:access"],
                expires_at=int(expires_at),
                resource=MCP_RESOURCE_URL,
                subject=session_id,
                claims={
                    "sub": session_id,
                    "diet": diet,
                    "allergens": allergens,
                    "city": city.strip(),
                    "budget": budget,
                },
            )

        except (JWTError, TypeError, ValueError):
            return None
