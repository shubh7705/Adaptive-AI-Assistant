from app.schemas.events import frames
from app.config.settings import settings
import asyncio
import hashlib
import json
import time
from app.services.browser_owner import browser_id, remember_browser, owner_digest
from app.api.personal_models import owned_model, unlock

from fastapi import HTTPException, Request
from fastapi.responses import StreamingResponse, JSONResponse
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.streaming import StreamingService
from app.config.logger import logger
from app.database.session import AsyncSessionLocal
from app.agents.intent.agent import IntentAgent
from app.agents.routing.model_selector import ModelSelectionAgent
from app.agents.routing.cost_optimizer import CostOptimizationAgent
from app.events.outcome_publisher import publish_outcome_event
from app.models.analytics import RoutingLog, RoutingOutcome
from app.models.registry import ModelRegistry
from app.schemas.cost import CostOptimization
from app.cache.semantic_cache import SemanticCacheManager
from app.memory.postgres_store import PostgresMemoryStore
from app.memory.redis_store import RedisMemoryStore


class ChatOrchestrator:
    def __init__(
        self,
        intent: IntentAgent | None,
        cache: SemanticCacheManager,
        selector: ModelSelectionAgent,
        cost: CostOptimizationAgent,
    ):
        self.intent = intent
        self.cache = cache
        self.selector = selector
        self.cost = cost

    async def stream(self, request, http_request: Request, db: AsyncSession):
        user_id = browser_id(http_request)
        memory_store = RedisMemoryStore()
        history = (await memory_store.get_history(request.session_id, user_id=user_id))[
            -6:
        ]
        if len(history) < 6:
            stored = await PostgresMemoryStore.recent(db, user_id, request.session_id)
            if len(stored) > len(history):
                history = stored
        cache_scope = hashlib.sha256(
            json.dumps([user_id, history], sort_keys=True).encode()
        ).hexdigest()

        def stream_response(events):
            response = StreamingResponse(frames(events), media_type="text/event-stream")
            remember_browser(response, http_request, user_id)
            return response

        # 0. Check Semantic Cache (Tier 1 exact match and Tier 2 semantic similarity)
        cache_manager = self.cache
        if not request.image and not request.manual_model_id and cache_manager.enabled:
            try:
                lookup_start = time.perf_counter()
                cached_entry = await cache_manager.get(request.query, scope=cache_scope)
                if cached_entry:
                    cached_response = cached_entry["response"]
                    match_type = cached_entry.get("match_type", "exact")
                    similarity = cached_entry.get("similarity", 1.0)
                    cached_model = cached_entry.get("model", settings.DEFAULT_MODEL)

                    # Find model_id in database for telemetry
                    res = await db.execute(
                        select(ModelRegistry.id).where(
                            ModelRegistry.name == cached_model
                        )
                    )
                    cached_model_id = res.scalars().first()

                    # Record Cache-Hit Routing Log in database
                    cache_log = RoutingLog(
                        owner=owner_digest(user_id),
                        model_id=cached_model_id,
                        intent_detected=cached_entry.get("metadata", {}).get(
                            "intent", "cached"
                        ),
                        complexity_score="low",
                        total_tokens=0,
                        latency_ms=(time.perf_counter() - lookup_start) * 1000,
                        estimated_cost=0.0,
                        cache_hit=True,
                        is_fallback=False,
                    )
                    cache_log.conversation_id = await PostgresMemoryStore.archive(
                        db, user_id, request.session_id, request.query, cached_response
                    )
                    db.add(cache_log)
                    await db.flush()
                    db.add(RoutingOutcome(log_id=cache_log.id, success=True))
                    await db.commit()

                    # Persist to session conversation history
                    await memory_store.add_message(
                        request.session_id,
                        {"role": "user", "content": request.query},
                        user_id=user_id,
                    )
                    await memory_store.add_message(
                        request.session_id,
                        {"role": "assistant", "content": cached_response},
                        user_id=user_id,
                    )

                    # Stream cached tokens
                    async def cached_stream():
                        display_model = f"{cached_model} (cached: {match_type})"
                        yield f"data: {json.dumps({'model': display_model, 'cache_hit': True, 'match_type': match_type, 'similarity': round(similarity, 3)})}\n\n"

                        words = cached_response.split(" ")
                        for i, word in enumerate(words):
                            token = word + (" " if i < len(words) - 1 else "")
                            yield f"data: {json.dumps({'token': token})}\n\n"
                            await asyncio.sleep(0.01)
                        yield "data: [DONE]\n\n"

                    return stream_response(cached_stream())
            except Exception as e:
                logger.warning(
                    f"SemanticCache check error: {type(e).__name__}. Falling through to live routing."
                )

        model_name = settings.DEFAULT_MODEL
        provider = "google"

        # 0. Check for Manual Model Selection
        model_id = None
        intent_task = "vision" if request.image else "chat"
        intent_complexity = "low"
        # Manual routing does not need classification, but telemetry still needs a safe fallback estimate.
        cost_data = CostOptimization(
            estimated_tokens=0,
            recommended_tier="fast",
            max_budget_usd=0.01,
            rationale="Manual-routing fallback estimate.",
        )

        runner_ups = []
        personal_key = None
        if request.manual_model_id and request.manual_model_id.startswith("personal-"):
            if request.image:
                raise HTTPException(
                    422,
                    "Use automatic routing or a registered vision model for images.",
                )
            personal = await owned_model(db, user_id, request.manual_model_id)
            model_name, provider = personal.name, personal.provider
            personal_key = unlock(personal)
        elif request.manual_model_id:
            logger.info(
                f"Manual routing requested for model ID: {request.manual_model_id}"
            )
            result = await db.execute(
                select(ModelRegistry).where(
                    ModelRegistry.id == request.manual_model_id, ModelRegistry.is_active
                )
            )
            manual_model = result.scalars().first()
            if manual_model and request.image and not manual_model.supports_vision:
                raise HTTPException(422, "Selected model does not support images.")
            if manual_model:
                model_name = manual_model.name
                provider = manual_model.provider
                model_id = manual_model.id
                logger.info(
                    f"MANUAL SELECTION SUCCESS: {model_name} (provider: {provider})"
                )
            else:
                raise HTTPException(404, "Selected model is unavailable.")
        else:
            # 1. Analyze intent before choosing a cost/quality tier.
            try:
                intent_agent = self.intent
                intent_data = await intent_agent.execute(request.query)
                logger.info(f"INTENT SUCCESS: {intent_data}")
            except Exception as e:
                logger.error(f"INTENT FAILED: {type(e).__name__}")
                # Fallback intent if analysis fails
                from app.schemas.intent import IntentClassification

                intent_data = IntentClassification(
                    task="chat",
                    confidence=0.5,
                    complexity="low",
                    requires_tools=False,
                    recommended_tier="fast",
                    rationale="Fallback default due to analysis failure.",
                )

            if request.image:
                intent_data = intent_data.model_copy(update={"task": "vision"})
            intent_task = intent_data.task
            intent_complexity = intent_data.complexity

            # 2. Use the dedicated optimizer so routing, budget, and tests agree.
            try:
                cost_data = self.cost.execute(request.query, intent_data)
            except Exception as e:
                logger.warning(
                    f"Cost optimization failed: {type(e).__name__}. Using conservative fallback."
                )
                cost_data = CostOptimization(
                    estimated_tokens=500,
                    recommended_tier=intent_data.recommended_tier,
                    max_budget_usd=0.01,
                    rationale="Fallback budget due to tokenization failure.",
                )
            logger.info(
                f"DYNAMIC TIER SELECTED: {cost_data.recommended_tier} "
                f"(Estimated Tokens: {cost_data.estimated_tokens})"
            )

            # 3. Dynamically Select Best Model
            model_selector = self.selector
            try:
                selection = await model_selector.execute(db, intent_data, cost_data)
                model_name = selection.selected_model_name
                provider = selection.provider
                model_id = selection.selected_model_id
                runner_ups = selection.runner_ups or []
                logger.info(
                    f"MODEL SELECTION SUCCESS: {model_name} (provider: {provider})"
                )
            except Exception as e:
                logger.error(f"MODEL SELECTION FAILED: {type(e).__name__}")
                # Fallback if no models in DB or selection fails
                if request.image:
                    raise HTTPException(503, "No vision model available.") from e
                model_name = settings.DEFAULT_MODEL
                provider = "google"

        # Save Routing Log
        if not model_id and personal_key is None:
            # Fallback query for ID if we defaulted
            result = await db.execute(
                select(ModelRegistry.id).where(ModelRegistry.name == model_name)
            )
            model_id = result.scalars().first()

        new_log = RoutingLog(
            owner=owner_digest(user_id),
            model_id=model_id,
            intent_detected=intent_task,
            complexity_score=intent_complexity,
        )
        db.add(new_log)
        await db.flush()
        routing_log_id = new_log.id

        streamer = StreamingService(
            model_name=model_name, provider=provider, personal_key=personal_key
        )
        if request.image and streamer.llm is None:
            raise HTTPException(503, "Vision provider unavailable.")
        prepared_fallback = None
        if streamer.llm is None:
            prepared_fallback = (
                streamer.find_fallback(runner_ups) if personal_key is None else None
            )
            if prepared_fallback is None:
                db.add(RoutingOutcome(log_id=routing_log_id, success=False))
                await db.commit()
                response = JSONResponse(
                    status_code=503,
                    content={
                        "detail": "No configured provider is available for this request."
                    },
                )
                remember_browser(response, http_request, user_id)
                return response
        await db.commit()

        async def instrumented_stream():
            started_at = time.perf_counter()
            output_tokens = 0
            collected_response_parts = []
            failed = False
            used_fallback = False
            served_model = model_name
            served_provider = provider
            completed = False
            try:
                async for event in streamer.stream_chat(
                    query=request.query,
                    session_id=request.session_id,
                    user_id=user_id,
                    history=history,
                    **({"image": request.image} if request.image else {}),
                    prepared_fallback=prepared_fallback,
                    fallback_candidates=runner_ups,
                ):
                    if event.startswith("data: "):
                        payload = event[6:].strip()
                        if payload == "[DONE]":
                            completed = True
                        else:
                            try:
                                parsed = json.loads(payload)
                                token = parsed.get("token", "")
                                if token:
                                    collected_response_parts.append(token)
                                failed = failed or bool(parsed.get("error"))
                                if parsed.get("fallback"):
                                    used_fallback = True
                                    served_model = parsed["model"]
                                    served_provider = parsed["provider"]
                            except json.JSONDecodeError:
                                logger.warning(
                                    "Ignoring malformed SSE event while collecting telemetry"
                                )
                    yield event
            except Exception:
                failed = True
                raise
            finally:
                latency_ms = (time.perf_counter() - started_at) * 1000
                success = completed and not failed
                total_tokens = 0

                # Save successful response to semantic cache
                if (
                    success
                    and not used_fallback
                    and not request.image
                    and not request.manual_model_id
                    and cache_manager.enabled
                ):
                    full_response_text = "".join(collected_response_parts).strip()
                    if full_response_text:
                        try:
                            await cache_manager.set(
                                query=request.query,
                                response=full_response_text,
                                model_name=model_name,
                                scope=cache_scope,
                                metadata={
                                    "intent": intent_task,
                                    "complexity": intent_complexity,
                                },
                            )
                        except Exception as cache_save_err:
                            logger.warning(
                                f"Failed to save response to semantic cache: {type(cache_save_err).__name__}"
                            )

                # A model can disappear between selection and streaming; telemetry must not break the response.
                try:
                    async with AsyncSessionLocal() as telemetry_db:
                        served_id = model_id
                        if used_fallback:
                            actual_id = await telemetry_db.scalar(
                                select(ModelRegistry.id).where(
                                    ModelRegistry.name == served_model,
                                    ModelRegistry.provider == served_provider,
                                )
                            )
                            served_id = actual_id
                        estimated_cost = 0.0
                        for attempt in streamer.attempts:
                            inputs, outputs = await asyncio.to_thread(
                                attempt.counts, request.query, history
                            )
                            total_tokens += inputs + outputs
                            output_tokens += outputs
                            if personal_key is None:
                                billed = await telemetry_db.scalar(
                                    select(ModelRegistry).where(
                                        ModelRegistry.name == attempt.name,
                                        ModelRegistry.provider == attempt.provider,
                                    )
                                )
                                if billed:
                                    estimated_cost += (
                                        inputs * billed.input_rate
                                        + outputs * billed.output_rate
                                    ) / 1000
                        log = await telemetry_db.get(RoutingLog, routing_log_id)
                        if log:
                            if success:
                                log.conversation_id = await PostgresMemoryStore.archive(
                                    telemetry_db,
                                    user_id,
                                    request.session_id,
                                    request.query,
                                    "".join(collected_response_parts),
                                )
                            log.total_tokens = total_tokens
                            log.latency_ms = latency_ms
                            log.estimated_cost = estimated_cost
                            log.is_fallback = used_fallback
                            log.model_id = served_id
                            telemetry_db.add(
                                RoutingOutcome(log_id=log.id, success=success)
                            )
                            await telemetry_db.commit()
                        if served_id:
                            await publish_outcome_event(
                                model_id=str(served_id),
                                task_type=intent_task,
                                latency_ms=latency_ms,
                                success=success,
                                tokens_per_sec=(output_tokens / (latency_ms / 1000))
                                if latency_ms
                                else 0.0,
                                cost=estimated_cost,
                            )
                except Exception as exc:
                    logger.warning(
                        f"Failed to finalize routing telemetry: {type(exc).__name__}"
                    )

        return stream_response(instrumented_stream())
