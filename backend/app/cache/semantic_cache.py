import asyncio
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Optional, Dict, Any

from app.config.settings import settings
from app.config.logger import logger

class SemanticCacheManager:
    """
    Two-tier Semantic Caching System:
    1. Tier 1: Exact-Match Key Cache (SHA-256 hash in Redis, with in-memory fallback).
    2. Tier 2: Semantic Vector Similarity Cache (SentenceTransformers + ChromaDB with cosine similarity).
    """

    _instance: Optional["SemanticCacheManager"] = None

    def __init__(
        self,
        score_threshold: Optional[float] = None,
        ttl_seconds: Optional[int] = None,
        persist_dir: Optional[str] = None,
    ):
        self.score_threshold = (
            score_threshold
            if score_threshold is not None
            else settings.SEMANTIC_CACHE_THRESHOLD
        )
        self.ttl_seconds = (
            ttl_seconds
            if ttl_seconds is not None
            else settings.SEMANTIC_CACHE_TTL_SECONDS
        )
        self.redis_url = settings.REDIS_URL
        self.enabled = settings.SEMANTIC_CACHE_ENABLED

        # In-memory fallback stores
        self._memory_exact_cache: Dict[str, Dict[str, Any]] = {}

        # Redis connection
        self._redis_client = None
        self._redis_available = False
        self._redis_checked = False

        # ChromaDB and Embedding Vector Model
        self._persist_dir = persist_dir
        self._chroma_client = None
        self._collection = None
        self._embedder = None
        self._init_vector_store()

        # Telemetry metrics
        self._exact_hits = 0
        self._semantic_hits = 0
        self._misses = 0

    async def _init_redis(self):
        if self._redis_checked:
            return
        self._redis_checked = True
        try:
            import redis.asyncio as redis
            client = redis.Redis.from_url(
                self.redis_url,
                decode_responses=True,
                socket_connect_timeout=2.0
            )
            await client.ping()
            self._redis_client = client
            self._redis_available = True
            logger.info("SemanticCache: Connected to Redis for Tier 1 exact-match cache.")
        except Exception as e:
            self._redis_client = None
            self._redis_available = False
            logger.warning(f"SemanticCache: Redis unavailable ({type(e).__name__}). Using in-memory fallback for Tier 1.")

    def _init_vector_store(self):
        try:
            import chromadb
            from sentence_transformers import SentenceTransformer

            # Determine persistent directory
            if not self._persist_dir:
                current_dir = Path(__file__).resolve().parent
                backend_root = current_dir.parents[1]
                self._persist_dir = str(backend_root / "data" / "chroma_cache_db")

            os.makedirs(self._persist_dir, exist_ok=True)

            self._chroma_client = chromadb.PersistentClient(path=self._persist_dir)
            self._collection = self._chroma_client.get_or_create_collection(
                name="llm_semantic_cache",
                metadata={"hnsw:space": "cosine"}
            )
            try:
                self._embedder = SentenceTransformer("all-MiniLM-L6-v2", local_files_only=True)
            except Exception:
                self._embedder = SentenceTransformer("all-MiniLM-L6-v2")
            count = self._collection.count()
            logger.info(f"SemanticCache: Initialized vector store with {count} cached entries.")
        except Exception as e:
            logger.warning(f"SemanticCache: Vector store initialization failed: {type(e).__name__}. Semantic matching disabled.")
            self._collection = None
            self._embedder = None

    def initialize_cache(self):
        """
        Maintains backwards compatibility for FastAPI app startup.
        Injects cache into LangChain globals when available.
        """
        try:
            from langchain_core.globals import set_llm_cache
            from langchain_core.caches import InMemoryCache

            set_llm_cache(InMemoryCache())
        except Exception as e:
            logger.warning(f"SemanticCache: LangChain global cache setup note: {type(e).__name__}")

    @staticmethod
    def _normalize_query(query: str) -> str:
        """Normalizes query for exact-match comparison."""
        return " ".join(query.strip().lower().split())

    @staticmethod
    def _hash_query(normalized_query: str) -> str:
        """Computes SHA-256 hash of normalized query."""
        return hashlib.sha256(normalized_query.encode("utf-8")).hexdigest()

    async def get(self, query: str, *, scope: str = "default") -> Optional[Dict[str, Any]]:
        """
        Checks cache for a query using two tiers:
        Tier 1: Exact match lookup (SHA-256 key).
        Tier 2: Semantic vector similarity search.
        """
        if not self.enabled or not query or not query.strip():
            return None

        await self._init_redis()
        normalized = self._normalize_query(query)
        query_hash = self._hash_query(json.dumps([scope, normalized]))
        now = time.time()

        # --- Tier 1: Exact Match Check ---
        exact_entry = None
        if self._redis_available and self._redis_client:
            try:
                raw = await self._redis_client.get(f"cache:exact:{query_hash}")
                if raw:
                    exact_entry = json.loads(raw)
            except Exception as e:
                logger.warning(f"SemanticCache: Redis exact lookup failed: {type(e).__name__}")

        if not exact_entry and query_hash in self._memory_exact_cache:
            entry = self._memory_exact_cache[query_hash]
            if entry.get("expires_at", 0) > now:
                exact_entry = entry
            else:
                del self._memory_exact_cache[query_hash]

        if exact_entry:
            self._exact_hits += 1
            logger.info(f"SemanticCache [HIT - Exact]: Query hash {query_hash[:8]} matched in cache.")
            return {
                "response": exact_entry["response"],
                "model": exact_entry.get("model", "cache"),
                "match_type": "exact",
                "similarity": 1.0,
                "cached_query": exact_entry.get("query", query),
            }

        # --- Tier 2: Semantic Vector Similarity Check ---
        if self._collection and self._embedder:
            try:
                # Embed input query
                vector = await asyncio.to_thread(self._embedder.encode, query)
                results = await asyncio.to_thread(
                    self._collection.query,
                    query_embeddings=[vector.tolist()],
                    where={"$and": [{"scope": scope}, {"expires_at": {"$gt": now}}]},
                    n_results=1
                )

                distances = results.get("distances", [[]])[0]
                documents = results.get("documents", [[]])[0]
                metadatas = results.get("metadatas", [[]])[0]

                if distances and documents:
                    cosine_distance = distances[0]
                    # In cosine distance space, similarity = 1.0 - distance
                    similarity = max(0.0, 1.0 - cosine_distance)

                    if similarity >= self.score_threshold:
                        self._semantic_hits += 1
                        meta = metadatas[0] if metadatas else {}
                        cached_query = meta.get("query", "similar prompt")
                        cached_model = meta.get("model", "cache")

                        logger.info(
                            f"SemanticCache [HIT - Semantic]: Similarity {similarity:.3f} "
                            f"(threshold: {self.score_threshold}) with prompt: '{cached_query[:60]}...'"
                        )
                        return {
                            "response": documents[0],
                            "model": cached_model,
                            "match_type": "semantic",
                            "similarity": similarity,
                            "cached_query": cached_query,
                        }
            except Exception as e:
                logger.warning(f"SemanticCache: Semantic vector lookup failed: {type(e).__name__}")

        self._misses += 1
        return None

    async def set(
        self,
        query: str,
        response: str,
        model_name: str = "default",
        metadata: Optional[Dict[str, Any]] = None,
        *,
        scope: str = "default",
    ) -> bool:
        """
        Stores query and response in both Tier 1 exact cache and Tier 2 semantic index.
        """
        if not self.enabled or not query or not response:
            return False

        await self._init_redis()
        normalized = self._normalize_query(query)
        query_hash = self._hash_query(json.dumps([scope, normalized]))
        now = time.time()
        expires_at = now + self.ttl_seconds

        meta = {
            "query": query,
            "model": model_name,
            "created_at": now,
            "expires_at": expires_at,
            **(metadata or {}),
            "scope": scope
        }

        entry_data = {
            "query": query,
            "response": response,
            "model": model_name,
            "created_at": now,
            "expires_at": expires_at,
        }

        # --- Tier 1: Store Exact Match ---
        if self._redis_available and self._redis_client:
            try:
                await self._redis_client.setex(
                    f"cache:exact:{query_hash}",
                    self.ttl_seconds,
                    json.dumps(entry_data)
                )
            except Exception as e:
                logger.warning(f"SemanticCache: Redis exact save failed: {type(e).__name__}")

        # In-memory store (capped at 1000 items)
        if len(self._memory_exact_cache) > 1000:
            oldest_key = next(iter(self._memory_exact_cache))
            del self._memory_exact_cache[oldest_key]
        self._memory_exact_cache[query_hash] = entry_data

        # --- Tier 2: Store in Vector Collection ---
        if self._collection and self._embedder:
            try:
                vector = await asyncio.to_thread(self._embedder.encode, query)
                await asyncio.to_thread(
                    self._collection.upsert,
                    ids=[query_hash],
                    embeddings=[vector.tolist()],
                    documents=[response],
                    metadatas=[meta]
                )
            except Exception as e:
                logger.warning(f"SemanticCache: Vector store upsert failed: {type(e).__name__}")

        logger.info(f"SemanticCache [SAVED]: Query hash {query_hash[:8]} cached successfully.")
        return True

    async def clear(self):
        """Clears all exact and semantic cached entries."""
        self._memory_exact_cache.clear()
        if self._redis_available and self._redis_client:
            try:
                keys = [key async for key in self._redis_client.scan_iter("cache:exact:*")]
                if keys:
                    await self._redis_client.delete(*keys)
            except Exception as e:
                logger.warning(f"SemanticCache: Redis clear error: {type(e).__name__}")

        if self._collection:
            try:
                # Delete and recreate collection
                await asyncio.to_thread(self._chroma_client.delete_collection, "llm_semantic_cache")
                self._collection = await asyncio.to_thread(
                    self._chroma_client.get_or_create_collection,
                    name="llm_semantic_cache",
                    metadata={"hnsw:space": "cosine"}
                )
            except Exception as e:
                logger.warning(f"SemanticCache: Chroma clear error: {type(e).__name__}")

        self._exact_hits = 0
        self._semantic_hits = 0
        self._misses = 0

    def get_stats(self) -> Dict[str, Any]:
        """Returns runtime performance statistics of the cache."""
        total_requests = self._exact_hits + self._semantic_hits + self._misses
        hit_rate = (
            ((self._exact_hits + self._semantic_hits) / total_requests * 100)
            if total_requests > 0
            else 0.0
        )
        vector_count = self._collection.count() if self._collection else 0
        return {
            "enabled": self.enabled,
            "threshold": self.score_threshold,
            "ttl_seconds": self.ttl_seconds,
            "exact_hits": self._exact_hits,
            "semantic_hits": self._semantic_hits,
            "misses": self._misses,
            "total_requests": total_requests,
            "hit_rate_pct": round(hit_rate, 2),
            "vector_entries_count": vector_count,
            "redis_available": self._redis_available,
        }


def get_semantic_cache() -> SemanticCacheManager:
    """Returns singleton instance of SemanticCacheManager."""
    if SemanticCacheManager._instance is None:
        SemanticCacheManager._instance = SemanticCacheManager()
    return SemanticCacheManager._instance
