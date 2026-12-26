import logging
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field
from app.agent.agent import run_agent
logger = logging.getLogger(__name__)
router = APIRouter(prefix="/agent", tags=["Genie Agent"])
class AgentChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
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
