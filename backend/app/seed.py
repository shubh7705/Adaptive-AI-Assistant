"""Idempotent bootstrap. Scores are initial estimates, not measured results."""
import asyncio
from sqlalchemy import select, delete
from app.database.session import AsyncSessionLocal
from app.models.registry import ModelRegistry
from app.models.analytics import ModelBenchmarks, ModelMetrics
import app.models.chat  # noqa: F401

# Coding, reasoning, math, creative, vision, arena
PRIORS = {
    "seed-gemini": (8.0, 8.1, 8.0, 8.5, 0, 1320),
    "seed-deepseek": (8.7, 8.8, 8.5, 8.2, 0, 1340),
    "seed-nemotron-3-openrouter": (8, 8.5, 8.6, 7.3, 0, 1280),
    "seed-ling-3-0-flash-vl-openrouter": (6, 7, 7, 7.8, 8.5, 1190),
    "seed-laguna-s-2-1-openrouter": (9, 8, 7.5, 7, 0, 1260),
    "seed-ling-3-0-flash-fin-openrouter": (7, 8, 8.7, 7, 0, 1210),
}


def benchmark(key):
    row = ModelBenchmarks(model_id=key)
    if key in PRIORS:
        (row.coding_score, row.reasoning_score, row.math_score,
         row.creative_score, row.vision_score, row.arena_score) = PRIORS[key]
    return row


async def seed():
    # Seed the database with default and free models
    async with AsyncSessionLocal() as session:
        # Purge removed models if they exist in the DB
        removed_model_ids = [
            "seed-llama-3-3-70b-groq",
            "seed-gpt-oss-120b-openrouter",
            "seed-gemma-4-31b-openrouter",
            "seed-llama3-1-8b-groq",
            "seed-qwen-3-6-27b-openrouter",
            "seed-kimi-k2-6-openrouter",
            "seed-nemotron-3-5-lightning-openrouter",
        ]
        await session.execute(
            delete(ModelRegistry).where(
                ModelRegistry.id.in_(removed_model_ids)
            )
        )
        await session.flush()

        result = await session.execute(select(ModelRegistry.id))
        existing_ids = {row for row in result.scalars().all()}

        result_names = await session.execute(select(ModelRegistry.name))
        existing_names = {row for row in result_names.scalars().all()}

        models_to_seed = [
            ModelRegistry(
                id="seed-gemini",
                tier="fast",
                name="gemini-2.5-flash",
                provider="google",
                description="Fast, cheap Google model for general queries.",
                cost_per_1k_tokens=0.00015,
                supports_streaming=True,
                supports_tools=True,
                is_active=True
            ),
            ModelRegistry(
                id="seed-deepseek",
                tier="powerful",
                name="deepseek/deepseek-chat",
                provider="openrouter",
                description="Powerful reasoning model for complex tasks.",
                cost_per_1k_tokens=0.00028,
                supports_streaming=True,
                supports_tools=True,
                is_active=True
            ),
            ModelRegistry(
                id="seed-nemotron-3-openrouter",
                tier="powerful",
                name="nvidia/nemotron-3-super-120b-a12b:free",
                provider="openrouter",
                description="NVIDIA Nemotron 3 Super for orchestration and complex multi-agent tasks.",
                cost_per_1k_tokens=0.00080,
                supports_streaming=True,
                supports_tools=True,
                is_active=True
            ),
            ModelRegistry(
                id="seed-ling-3-0-flash-vl-openrouter",
                tier="tiny",
                name="inclusionai/ling-3.0-flash-vl:free",
                provider="openrouter",
                description="InclusionAI Ling 3.0 Flash VL multimodal vision-language free model.",
                cost_per_1k_tokens=0.0,
                supports_streaming=True,
                supports_vision=True,
                supports_tools=True,
                is_active=True
            ),
            ModelRegistry(
                id="seed-laguna-s-2-1-openrouter",
                tier="powerful",
                name="poolside/laguna-s-2.1:free",
                provider="openrouter",
                description="Poolside Laguna S 2.1 advanced coding and reasoning free model.",
                cost_per_1k_tokens=0.0,
                supports_streaming=True,
                supports_vision=False,
                supports_tools=True,
                is_active=True
            ),
            ModelRegistry(
                id="seed-ling-3-0-flash-fin-openrouter",
                tier="fast",
                name="inclusionai/ling-3.0-flash-fin:free",
                provider="openrouter",
                description="InclusionAI Ling 3.0 Flash Fin financial and analytical domain free model.",
                cost_per_1k_tokens=0.0,
                supports_streaming=True,
                supports_vision=False,
                supports_tools=True,
                is_active=True
            )
        ]

        for m in models_to_seed:
            if m.id not in existing_ids and m.name not in existing_names:
                session.add(m)
                await session.flush()

                # Seed default benchmarks and metrics for new models
                session.add(benchmark(m.id))
                session.add(ModelMetrics(model_id=m.id))

        # Backfill existing models with benchmarks/metrics and non-zero pricing if needed
        result = await session.execute(select(ModelBenchmarks.model_id))
        existing_benchmark_ids = set(result.scalars().all())

        result = await session.execute(select(ModelMetrics.model_id))
        existing_metric_ids = set(result.scalars().all())

        for m_id in existing_ids:
            if m_id not in existing_benchmark_ids:
                session.add(benchmark(m_id))
            if m_id not in existing_metric_ids:
                session.add(ModelMetrics(model_id=m_id))

        # Upgrade unchanged default rows without overwriting measured scores.
        for row in await session.scalars(select(ModelBenchmarks).where(ModelBenchmarks.model_id.in_(PRIORS.keys()))):
            if (row.arena_score == 1000 and row.vision_score == 0 and
                    row.coding_score == row.math_score == row.reasoning_score == row.creative_score == 5):
                (row.coding_score, row.reasoning_score, row.math_score,
                 row.creative_score, row.vision_score, row.arena_score) = PRIORS[row.model_id]
        await session.commit()



if __name__ == "__main__":
    asyncio.run(seed())
