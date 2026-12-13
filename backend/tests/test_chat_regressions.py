from collections import defaultdict
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.services import chat_orchestrator as chat
from app.agents.intent.agent import IntentAgent
from app.agents.routing.candidate_ranker import CandidateRanker
from app.database.base import Base
from app.database.session import get_db
from app.models.registry import ModelRegistry
from app.services.streaming import StreamingService


@pytest.fixture
async def chat_app(app, monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with sessions() as db:
        db.add(ModelRegistry(id="primary", name="primary", provider="google"))
        await db.commit()

    async def database():
        async with sessions() as db:
            yield db

    from app.cache.semantic_cache import SemanticCacheManager
    app.state.cache = SemanticCacheManager(initialize=False)
    monkeypatch.setattr(app.state.cache, "_init_redis", AsyncMock())
    app.state.intent = AsyncMock()
    app.state.intent.execute.side_effect = RuntimeError("no classifier")
    history = defaultdict(list)

    async def read_history(self, session_id, user_id):
        return history[user_id, session_id][:]

    async def add_message(self, session_id, message, user_id):
        history[user_id, session_id].append(message)

    monkeypatch.setitem(app.dependency_overrides, get_db, database)
    monkeypatch.setattr(chat, "AsyncSessionLocal", sessions)
    monkeypatch.setattr(chat, "publish_outcome_event", AsyncMock())
    monkeypatch.setattr(chat.RedisMemoryStore, "get_history", read_history)
    monkeypatch.setattr(chat.RedisMemoryStore, "add_message", add_message)
    selection = SimpleNamespace(selected_model_name="primary", provider="google",
                                selected_model_id="primary", runner_ups=[])
    monkeypatch.setattr(chat.ModelSelectionAgent, "execute", AsyncMock(return_value=selection))
    try:
        yield app
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_missing_credentials_are_failed_and_never_cached(chat_app, monkeypatch):
    monkeypatch.setattr(StreamingService, "_create_llm", lambda *args: None)
    async with AsyncClient(transport=ASGITransport(app=chat_app), base_url="http://test") as client:
        for _ in range(2):
            reply = await client.post("/api/v1/chat/stream", json={"query": "hello"})
            assert reply.status_code == 503
            assert "provider" in reply.json()["detail"]
            assert '"token"' not in reply.text
        summary = (await client.get("/api/v1/analytics/summary")).json()
        assert summary["total_requests"] == 2
        assert summary["success_rate"] == summary["cache_hit_rate"] == 0


@pytest.mark.asyncio
async def test_browser_and_context_isolation(chat_app, monkeypatch):
    class EchoHistory:
        async def astream(self, messages):
            yield SimpleNamespace(content="previous: " + str(len(messages) - 1))

    monkeypatch.setattr(StreamingService, "_create_llm", lambda *args: EchoHistory())
    async with AsyncClient(transport=ASGITransport(app=chat_app), base_url="http://test") as client:
        async def ask(session):
            return (await client.post("/api/v1/chat/stream", json={"query": "Repeat", "session_id": session})).text

        first = await ask("shared")
        assert "previous: 0" in first
        assert "previous: 2" in await ask("shared")
        assert '"cache_hit": true' in await ask("fresh")
        client.cookies.clear()
        other = await ask("shared")
        assert "previous: 0" in other and "cache_hit" not in other


@pytest.mark.asyncio
async def test_runner_up_uses_its_provider(chat_app, monkeypatch):
    primary = SimpleNamespace(id="primary", name="primary", provider="google")
    secondary = SimpleNamespace(id="backup", name="backup", provider="openrouter")
    runners = CandidateRanker.select_best_model(
        [(primary, 90, {}), (secondary, 60, {})], {"primary": {}, "backup": {}}
    )[-1]
    async with chat.AsyncSessionLocal() as db:
        db.add(ModelRegistry(id="backup", name="backup", provider="openrouter"))
        await db.commit()
    selection = SimpleNamespace(selected_model_name="primary", provider="google",
                                selected_model_id="primary", runner_ups=runners)
    monkeypatch.setattr(chat.ModelSelectionAgent, "execute", AsyncMock(return_value=selection))

    class Backup:
        async def astream(self, messages):
            yield SimpleNamespace(content="recovered")

    class Broken:
        async def astream(self, messages):
            raise RuntimeError("primary unavailable")
            yield

    def factory(self, name, provider):
        if name == "primary":
            return Broken()
        return Backup() if (name, provider) == ("backup", "openrouter") else None

    monkeypatch.setattr(StreamingService, "_create_llm", factory)
    async with AsyncClient(transport=ASGITransport(app=chat_app), base_url="http://test") as client:
        reply = await client.post("/api/v1/chat/stream", json={"query": "hello"})
        assert "recovered" in reply.text and '"error"' not in reply.text
        assert (await client.get("/api/v1/analytics/summary")).json()["success_rate"] == 100


@pytest.mark.asyncio
async def test_preload_failure_allows_startup_and_retry(app, monkeypatch):

    monkeypatch.setattr(chat.SemanticCacheManager, "_init_vector_store", lambda self: None)
    def unavailable(self):
        raise RuntimeError("embedding unavailable")
    monkeypatch.setattr(IntentAgent, "_initialize_chroma", unavailable)
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with app.router.lifespan_context(app):
            assert app.state.intent is None
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                assert (await client.get("/api/v1/health")).status_code == 200
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_personal_model_lifecycle(chat_app, monkeypatch):
    from cryptography.fernet import Fernet
    from pydantic import SecretStr
    from app.api import personal_models
    from app.config.settings import settings
    from app.models.registry import PersonalModel
    from app.providers import model_validator
    from app.services import streaming

    monkeypatch.setattr(settings, "MODEL_KEY_ENCRYPTION_KEY", SecretStr(Fernet.generate_key().decode()))
    calls = []

    class Provider:
        async def ainvoke(self, prompt):
            if self.key == "wrong":
                error = RuntimeError("sensitive provider error")
                error.status_code = 401
                raise error
            return SimpleNamespace(content="OK")

        async def astream(self, messages):
            yield SimpleNamespace(content="chat confirmed")

    def client_for(name, provider, *, api_key, probe=False):
        calls.append((name, provider, api_key, probe))
        client = Provider()
        client.key = api_key
        return client

    monkeypatch.setattr(model_validator, "provider_client", client_for)
    monkeypatch.setattr(streaming, "provider_client", client_for)
    base = "/api/v1/registry/personal"
    transport = ASGITransport(app=chat_app)
    async with AsyncClient(transport=transport, base_url="http://test") as user:
        body = {"name": "primary", "provider": "groq", "api_key": "user-secret-value"}
        malformed = await user.post(base, json={"api_key": body["api_key"]})
        assert malformed.status_code == 422 and body["api_key"] not in malformed.text
        assert (await user.post(base, json={**body, "api_key": "wrong"})).status_code == 403
        assert (await user.get(base)).json() == []
        created = await user.post(base, json=body)
        assert created.status_code == 201, created.text
        assert body["api_key"] not in created.text
        model_id = created.json()["id"]
        url = base + "/" + model_id
        assert (await user.post(base, json=body)).status_code == 409
        async with chat.AsyncSessionLocal() as db:
            model = await db.get(PersonalModel, model_id)
            assert body["api_key"].encode() not in model.encrypted_key
            assert personal_models.unlock(model) == body["api_key"]
        async with AsyncClient(transport=transport, base_url="http://test") as other:
            assert (await other.get(base)).json() == []
            assert (await other.post(url + "/check")).status_code == 404
            assert (await other.delete(url)).status_code == 404
            assert (await other.post("/api/v1/chat/stream", json={"query": "hi", "manual_model_id": model_id})).status_code == 404
            assert (await other.post(base, json={**body, "api_key": "another-key"})).status_code == 201
        assert (await user.patch(url, json={"api_key": "wrong"})).status_code == 403
        assert (await user.post(url + "/check")).status_code == 200
        assert calls[-1] == ("primary", "groq", body["api_key"], True)
        reply = await user.post("/api/v1/chat/stream", json={"query": "hi", "manual_model_id": model_id})
        assert "chat confirmed" in reply.text
        assert calls[-1] == ("primary", "groq", body["api_key"], False)
        assert (await user.patch(url, json={"api_key": "new-key"})).status_code == 200
        assert (await user.delete(url)).status_code == 204
        assert (await user.get(base)).json() == []
