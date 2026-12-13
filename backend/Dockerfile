# ==============================================================================
# Adaptive Chat AI - High-Performance, Minimal Backend Dockerfile
# ==============================================================================

# Stage 1: Runtime Base (Debian Bookworm Slim for glibc compatibility)
FROM python:3.15-slim-bookworm

# Avoid interactive prompts during apt installs
ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH=/app \
    HF_HOME=/home/appuser/.cache/huggingface

# Install only essential runtime C libraries (libgomp1 for FAISS OpenMP, libpq5 for PostgreSQL)
# Clean apt caches immediately to minimize layer size
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    libpq5 \
    && rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/*

# Copy statically compiled uv binary from official image (avoids pip overhead)
COPY --from=ghcr.io/astral-sh/uv:0.11.24 /uv /uvx /bin/

# Set working directory
WORKDIR /app

# Copy dependency specifications first to leverage Docker layer caching
COPY pyproject.toml uv.lock ./

RUN uv sync --frozen --no-dev
RUN useradd --create-home appuser && mkdir -p /app/data /app/logs /home/appuser/.cache/huggingface && chown appuser:appuser /app/data /app/logs /home/appuser/.cache /home/appuser/.cache/huggingface
ARG PRELOAD_MODELS=true
ARG LAYA_MODEL_NAME=convaiinnovations/laya
USER appuser
ENV TIKTOKEN_CACHE_DIR=/home/appuser/.cache/tiktoken
RUN python -c "import tiktoken; tiktoken.get_encoding('cl100k_base')"
RUN if [ "$PRELOAD_MODELS" = true ]; then python -c "import os, laya; from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2'); laya.load(os.environ['LAYA_MODEL_NAME'])"; fi
COPY backend/app /app/app
COPY backend/dataset /app/dataset
COPY backend/alembic /app/alembic
COPY backend/alembic.ini backend/entrypoint.sh /app/
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/v1/health')"
ENTRYPOINT ["sh", "/app/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
