
from fastapi import FastAPI

from app.api.health import router as health_router
from app.api.restaurants import router as restaurants_router
from app.api.eval import router as eval_router
from app.api.cart import router as cart_router

app = FastAPI(
    title="Twiggy Genie API",
    description="AI-powered food ordering platform using MCP",
    version="1.0.0",
)

app.include_router(health_router, prefix="/api")
app.include_router(restaurants_router, prefix="/api")
app.include_router(eval_router, prefix="/api")
app.include_router(cart_router, prefix="/api")


@app.get("/")
async def root():
    return {
        "message": "Welcome to Twiggy Genie!",
        "status": "running",
    }
