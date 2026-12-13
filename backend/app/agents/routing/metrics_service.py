from sqlalchemy import case, update, event
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.models.analytics import ModelMetrics
from app.config.settings import settings
from typing import Dict, List
import time

class MetricsService:
    """
    Stage 5: Runtime Metrics
    Fetches and manages runtime metrics for routing scoring, with a short TTL
    in-process cache so the routing hot-path never hits Postgres directly.
    """
    _cache: Dict[frozenset[str] | None, tuple] = {}  # key -> (data, expires_at)

    def __init__(self, db: AsyncSession):
        self.db = db
        self._ttl = settings.ROUTING_CACHE_TTL_SECONDS

    @classmethod
    def invalidate(cls, model_id: str):
        """Call after writing updated metrics to drop stale cache entries."""
        cls._cache = {k: v for k, v in cls._cache.items() if k is not None and model_id not in k}

    async def get_metrics(self, eligible_ids: List[str] = None) -> Dict[str, ModelMetrics]:
        cache_key = None if eligible_ids is None else frozenset(eligible_ids)
        now = time.monotonic()
        if cache_key in MetricsService._cache:
            data, expires_at = MetricsService._cache[cache_key]
            if now < expires_at:
                return data

        if eligible_ids is not None:
            result = await self.db.execute(select(ModelMetrics).where(ModelMetrics.model_id.in_(eligible_ids)))
        else:
            result = await self.db.execute(select(ModelMetrics))
        metrics = result.scalars().all()
        data = {m.model_id: m for m in metrics}

        MetricsService._cache[cache_key] = (data, now + self._ttl)
        return data
    async def get_metrics_for_model(self, model_id: str) -> ModelMetrics:
        result = await self.db.execute(select(ModelMetrics).where(ModelMetrics.model_id == model_id))
        return result.scalars().first()
        
    async def update_metrics_after_request(self, model_id: str, latency_ms: float, success: bool, tokens_per_sec: float = 0.0):
        m = ModelMetrics
        insert = sqlite_insert if self.db.get_bind().dialect.name == "sqlite" else pg_insert
        await self.db.execute(insert(m).values(model_id=model_id).on_conflict_do_nothing(index_elements=["model_id"]))
        count = m.requests + 1
        successes = m.successful_requests + int(success)
        failures = m.failed_requests + int(not success)

        def average(column, sample):
            return case((column > 0, column * 0.9 + sample * 0.1), else_=sample)

        await self.db.execute(update(m).where(m.model_id == model_id).values(
            requests=count, successful_requests=successes, failed_requests=failures,
            success_rate=successes / count, error_rate=failures / count,
            average_latency_ms=average(m.average_latency_ms, latency_ms),
            average_tokens_per_sec=average(m.average_tokens_per_sec, tokens_per_sec)
            if tokens_per_sec > 0 else m.average_tokens_per_sec,
        ).execution_options(synchronize_session=False))
        event.listen(self.db.sync_session, "after_commit", lambda _: self.invalidate(model_id), once=True)
