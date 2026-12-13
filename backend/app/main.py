from contextlib import asynccontextmanager
import app.models.chat  # noqa: F401

import asyncio

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from prometheus_fastapi_instrumentator import Instrumentator

from app.config.settings import settings
from app.api.api_v1 import api_router
from app.config.logger import logger, setup_logging
from app.cache.semantic_cache import get_semantic_cache

def create_app() -> FastAPI:
    # Initialize Loguru
    setup_logging()
    
    # Initialize Semantic Cache
    cache_manager = get_semantic_cache()
    cache_manager.initialize_cache()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings.validate_deployment()
        # Preload Intent Classifier to eliminate first-request cold-start latency
        try:
            from app.agents.intent.agent import IntentAgent
            IntentAgent()
        except Exception as e:
            logger.warning(f"Could not preload IntentAgent in lifespan: {type(e).__name__}")

        # Start the async outcome consumer background task.
        # It reads from Redis Streams and updates MetricsService + HistoryService
        # asynchronously, fully decoupled from the request path.
        from app.events.outcome_consumer import start_outcome_consumer
        consumer_task = asyncio.create_task(start_outcome_consumer())

        yield

        # Graceful shutdown: cancel the consumer task
        consumer_task.cancel()
        try:
            await consumer_task
        except asyncio.CancelledError:
            pass

    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="Intelligent Multi-Model AI Router API",
        openapi_url="/api/v1/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan
    )

    # Instrument Prometheus Metrics
    Instrumentator().instrument(app).expose(app, endpoint="/metrics")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Validation errors can include the original input, including a submitted API key.
    from fastapi.exceptions import RequestValidationError

    from fastapi.responses import JSONResponse

    @app.exception_handler(RequestValidationError)
    async def redact_credentials(request, exc):
        if request.url.path.startswith("/api/v1/registry/personal"):
            return JSONResponse(status_code=422, content={"detail": "Check the provider, model ID and API key."})
        return JSONResponse(status_code=422, content={"detail": "Invalid request."})

    # Include the main API router
    app.include_router(api_router, prefix="/api/v1")

    @app.get("/")
    async def root():
        return {
            "message": "Welcome to Adaptive Chat AI",
            "docs": "/docs",
            "health": "/api/v1/health"
        }

    return app

app = create_app()

if __name__ == "__main__":
    # Allows running this file directly for development
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
