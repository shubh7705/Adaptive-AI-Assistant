from types import SimpleNamespace

import pytest
from sqlalchemy import select, text

from app.agents.routing.capability_filter import CapabilityFilter
from app.agents.routing.metrics_service import MetricsService
from app.agents.routing.benchmark_service import BenchmarkService
from app.database.session import AsyncSessionLocal
from app.models.analytics import ModelMetrics
from app.models.registry import ModelRegistry
from app.schemas.cost import ModelTier
from app.services.usage import AttemptUsage


@pytest.mark.parametrize("tier", list(ModelTier))
def test_tier_is_independent_of_price(tier):
    models = [ModelRegistry(id=t.value, tier=t, cost_per_1k_tokens=0, is_active=True) for t in ModelTier]
    intent = SimpleNamespace(task="chat", requires_tools=False)
    selected = CapabilityFilter.filter(models, intent, recommended_tier=tier)
    assert [model.id for model in selected.models] == [tier.value]


@pytest.mark.parametrize("service", [MetricsService, BenchmarkService])
def test_exact_cache_invalidation(service, monkeypatch):
    monkeypatch.setattr(service, "_cache", {None: (), frozenset(["abc"]): (), frozenset(["abc2"]): ()})
    service.invalidate("abc")
    assert list(service._cache) == [frozenset(["abc2"])]


def test_usage_counts_whole_text_and_prefers_provider_metadata():
    usage = AttemptUsage("example", "google", ["hel", "lo"])
    assert usage.counts("hello", []) == (1, 1)
    usage.observe(SimpleNamespace(usage_metadata={"input_tokens": 42, "output_tokens": 9}))
    assert usage.counts("hello", []) == (42, 9)


async def test_atomic_metrics_and_utc():
    async with AsyncSessionLocal() as db:
        if db.get_bind().dialect.name == "sqlite":
            assert await db.scalar(text("PRAGMA foreign_keys")) == 1
        model = ModelRegistry(name="temporary-metrics-test", provider="google")
        db.add(model)
        await db.flush()
        service = MetricsService(db)
        await service.update_metrics_after_request(model.id, 100, True)
        await service.update_metrics_after_request(model.id, 200, False)
        stats = await db.scalar(select(ModelMetrics).where(ModelMetrics.model_id == model.id))
        assert (stats.requests, stats.success_rate, stats.error_rate) == (2, 0.5, 0.5)
        assert stats.average_latency_ms == 110
        assert stats.last_updated.utcoffset().total_seconds() == 0
        await db.rollback()


def test_vision_is_a_hard_constraint():
    from types import SimpleNamespace
    from app.agents.routing.capability_filter import CapabilityFilter
    intent = SimpleNamespace(task="vision", requires_tools=False)
    text = SimpleNamespace(id="text", is_active=True, supports_vision=False)
    assert not CapabilityFilter.filter([text], intent).models


async def test_write_guards(client):
    assert (await client.delete("/api/v1/registry/unknown")).status_code == 403
    response = await client.post("/api/v1/chat/stream", json={"query": "hi"}, headers={"Origin": "https://other.invalid"})
    assert response.status_code == 403
    response = await client.post("/api/v1/chat/stream", json={"api_key": "sensitive-example"})
    assert response.status_code == 422 and "sensitive-example" not in response.text


async def test_archive_is_owner_scoped():
    from app.memory.postgres_store import PostgresMemoryStore
    from app.database.session import AsyncSessionLocal
    async with AsyncSessionLocal() as db:
        await PostgresMemoryStore.archive(db, "one", "same", "hello", "world")
        assert await PostgresMemoryStore.recent(db, "two", "same") == []
        history = await PostgresMemoryStore.recent(db, "one", "same")
        assert [item["content"] for item in history] == ["hello", "world"]
        await db.rollback()
