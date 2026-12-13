from fastapi import Request, Response
from pydantic import BaseModel
from sqlalchemy import text
from redis.asyncio import Redis
from app.database.session import engine
from app.config.settings import settings
from app.memory import redis_store
from fastapi import APIRouter
from app.api.registry import router as registry_router
from app.api.analytics import router as analytics_router
from app.api.chat import router as chat_router
from app.api.routing import router as routing_router

from app.api.personal_models import router as personal_router

api_router = APIRouter()
api_router.include_router(
    personal_router, prefix="/registry/personal", tags=["personal models"]
)

api_router.include_router(registry_router, prefix="/registry", tags=["registry"])
api_router.include_router(analytics_router, prefix="/analytics", tags=["analytics"])
api_router.include_router(chat_router, prefix="/chat", tags=["chat"])
api_router.include_router(routing_router, prefix="/route", tags=["routing"])


@api_router.get("/health", tags=["health"])
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


class Readiness(BaseModel):
    database: bool
    redis: bool
    embeddings: bool
    provider: bool
    memory_fallback: bool
    ready: bool


@api_router.get("/ready", responses={503: {"model": Readiness}}, tags=["health"])
async def ready(request: Request, response: Response) -> Readiness:
    import asyncio

    database = redis = False
    try:
        async with asyncio.timeout(3), engine.connect() as conn:
            database = await conn.scalar(text("SELECT 1")) == 1
    except Exception:
        pass
    try:
        async with asyncio.timeout(3), Redis.from_url(settings.REDIS_URL) as client:
            redis = bool(await client.ping())
    except Exception:
        pass
    embeddings = (
        getattr(getattr(request.app.state, "intent", None), "_model", None) is not None
    )
    provider = any(
        key and not key.get_secret_value().startswith(("your_", "change_me"))
        for key in (
            settings.GOOGLE_API_KEY,
            settings.GROQ_API_KEY,
            settings.OPENROUTER_API_KEY,
        )
    )
    available = database and redis and embeddings and provider
    if not available:
        response.status_code = 503
    return Readiness(
        database=database,
        redis=redis,
        embeddings=embeddings,
        provider=provider,
        memory_fallback=not redis or redis_store._redis_warned,
        ready=available,
    )
