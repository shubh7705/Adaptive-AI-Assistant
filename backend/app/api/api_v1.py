from fastapi import APIRouter
from app.api.registry import router as registry_router
from app.api.analytics import router as analytics_router
from app.api.chat import router as chat_router
from app.api.routing import router as routing_router

from app.api.personal_models import router as personal_router

api_router = APIRouter()
api_router.include_router(personal_router, prefix="/registry/personal", tags=["personal models"])

api_router.include_router(registry_router, prefix="/registry", tags=["registry"])
api_router.include_router(analytics_router, prefix="/analytics", tags=["analytics"])
api_router.include_router(chat_router, prefix="/chat", tags=["chat"])
api_router.include_router(routing_router, prefix="/route", tags=["routing"])

@api_router.get("/health", tags=["health"])
async def health_check():
    """
    Health check endpoint to verify the API is up and running.
    """
    from app.memory import redis_store
    return {"memory_fallback": redis_store._redis_warned, "status": "ok", "message": "Adaptive Chat API is healthy"}
