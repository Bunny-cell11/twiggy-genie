
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.health import router as health_router
from app.api.restaurants import router as restaurants_router
from app.api.eval import router as eval_router
from app.api.cart import router as cart_router
from app.api.orders import router as orders_router
from app.api.agent import router as agent_router

from app.mcp.server import mcp, mcp_http_app


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="Twiggy Genie API",
    description="AI-powered food ordering platform using MCP",
    version="1.0.0",
    lifespan=lifespan,
)

# API routes
app.include_router(health_router, prefix="/api")
app.include_router(restaurants_router, prefix="/api")
app.include_router(eval_router, prefix="/api")
app.include_router(cart_router, prefix="/api")
app.include_router(orders_router, prefix="/api")
app.include_router(agent_router, prefix="/api")

# MCP server
app.mount("/mcp", mcp_http_app)

# Frontend
PROJECT_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIR = PROJECT_ROOT / "frontend"

app.mount(
    "/",
    StaticFiles(directory=str(FRONTEND_DIR), html=True),
    name="frontend",
)
