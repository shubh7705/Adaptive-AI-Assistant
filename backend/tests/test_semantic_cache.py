import pytest
from unittest.mock import AsyncMock

import shutil
import tempfile
from app.cache.semantic_cache import SemanticCacheManager

@pytest.fixture
async def temp_cache(monkeypatch):
    monkeypatch.setattr(SemanticCacheManager, "_init_redis", AsyncMock())
    """Provides an isolated SemanticCacheManager with a temporary ChromaDB directory."""
    temp_dir = tempfile.mkdtemp()
    from unittest.mock import MagicMock
    import numpy as np
    embedder = MagicMock()
    embedder.encode.side_effect = lambda text: np.array([1., 0.] if "France" in text else [0., 1.])
    cache = SemanticCacheManager(
        embedder=embedder,
        score_threshold=0.80,
        ttl_seconds=3600,
        persist_dir=temp_dir
    )
    yield cache
    await cache.clear()
    shutil.rmtree(temp_dir, ignore_errors=True)

@pytest.mark.asyncio
async def test_cache_miss_when_empty(temp_cache):
    result = await temp_cache.get("Hello world")
    assert result is None

@pytest.mark.asyncio
async def test_exact_match_cache_hit(temp_cache):
    query = "What is the capital of Germany?"
    response = "The capital of Germany is Berlin."

    # Save to cache
    saved = await temp_cache.set(query, response, model_name="test-model")
    assert saved is True

    # Exact query
    hit = await temp_cache.get(query)
    assert hit is not None
    assert hit["response"] == response
    assert hit["match_type"] == "exact"
    assert hit["similarity"] == 1.0

@pytest.mark.asyncio
async def test_exact_match_case_and_whitespace_normalization(temp_cache):
    query = "Explain quantum computing in simple terms."
    response = "Quantum computing uses qubits to perform calculations in superposition."

    await temp_cache.set(query, response, model_name="test-model")

    # Slight variation in whitespace and case
    hit = await temp_cache.get("   explain quantum computing in simple terms.   ")
    assert hit is not None
    assert hit["response"] == response
    assert hit["match_type"] == "exact"

@pytest.mark.asyncio
async def test_semantic_similarity_cache_hit(temp_cache):
    original_query = "What is the capital of France?"
    response = "Paris is the capital of France."

    await temp_cache.set(original_query, response, model_name="test-model")

    # Semantically equivalent query with different wording
    similar_query = "Can you tell me the capital city of France?"
    hit = await temp_cache.get(similar_query)

    assert hit is not None
    assert hit["response"] == response
    assert hit["match_type"] in ["semantic", "exact"]
    assert hit["similarity"] >= 0.80

@pytest.mark.asyncio
async def test_semantic_cache_miss_on_unrelated_query(temp_cache):
    await temp_cache.set(
        "What is the capital of France?",
        "Paris is the capital of France.",
        model_name="test-model"
    )

    # Completely unrelated query
    hit = await temp_cache.get("How do I fix a leaking water pipe in the bathroom?")
    assert hit is None

@pytest.mark.asyncio
async def test_cache_clear(temp_cache):
    await temp_cache.set("Test question", "Test answer", model_name="test-model")
    assert await temp_cache.get("Test question") is not None

    await temp_cache.clear()
    assert await temp_cache.get("Test question") is None
