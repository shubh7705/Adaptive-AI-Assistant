# Adaptive Chat AI

Adaptive Chat AI combines a Next.js chat interface with a FastAPI gateway. Choose a model in the composer or use automatic routing. The Models page lets a browser save a provider, model ID and API key, check availability, replace a key and remove a model. Google, Groq and OpenRouter are supported. Availability checks send a small provider request and can incur charges.

## Start with Docker

1. Copy `.env.example` to `.env`. Replace the example PostgreSQL password with a strong URL-safe value. Set at least one supported provider key. Generate separate secrets for cookie signing, admin requests and personal key encryption as described below.
2. Run `docker compose up --build` from the repository root. The backend entrypoint validates settings, runs Alembic and seeds the registry. The first build downloads model weights. Chroma indexes, Hugging Face downloads, Redis data and PostgreSQL data use named volumes.
3. Open [chat](http://localhost:3000/chat) and [FastAPI docs](http://localhost:8000/docs). Use Settings to check dependencies. The frontend waits for backend liveness. Readiness can still be degraded.

Before upgrading an existing installation, back up PostgreSQL and the model encryption key. Changing the password in Compose does not rotate credentials in an existing database. Check Redis persistence compatibility before reusing a Redis Stack volume with Redis 7. Existing unsigned browser cookies are rejected. Users must register personal models again. Existing unowned analytics stay private. Legacy user tables are left intact on upgraded databases.

## Configuration

Keep secrets outside Git. Run `python -c "import secrets; print(secrets.token_hex(32))"` separately for each random secret. After installing dependencies, use `uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` for the encryption key.

| Variable | Purpose |
| --- | --- |
| `ENVIRONMENT` | Defaults to `development`. Set to `production` for deployment checks and JSON logging. |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Compose defaults to user `admin` and database `adaptivechat`. A password is required. |
| `DATABASE_URL` | Async SQLAlchemy URL for local runs. Use `postgresql+asyncpg://...` or `sqlite+aiosqlite:///./adaptivechat.db`. Compose sets its own PostgreSQL URL. |
| `REDIS_URL` | Defaults to `redis://localhost:6379/0`. Compose uses service DNS. |
| `ADMIN_API_KEY` | Random admin secret for registry writes. Omit in development to disable those operations. |
| `COOKIE_SECRET` | Stable random signing secret shared by all workers. The temporary development default changes at restart. Rotating invalidates browser identities. |
| `MODEL_KEY_ENCRYPTION_KEY` | Stable Fernet key required for saved credentials. Back up separately. |
| `GOOGLE_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY` | System credentials. Readiness checks configuration only. |
| `DEFAULT_MODEL` | Google fallback model, default `gemini-2.5-flash`. |
| `CORS_ORIGINS` | Allowed browser origins, as a JSON array or comma-separated values. Include scheme and port. |
| `NEXT_PUBLIC_API_URL` | Browser-reachable backend origin at frontend build time, default `http://localhost:8000`. Rebuild after changing. |
| `ALLOWED_DEV_ORIGINS` | Optional comma-separated Next.js development hosts. |
| `CHAT_PER_MINUTE`, `PROBES_PER_MINUTE` | Per-client-IP limits of 30 streams and 15 personal provider operations per minute by default. |
| `LAYA_ENABLED`, `LAYA_MODEL_NAME`, `LAYA_CONFIDENCE_THRESHOLD` | Default to true, `convaiinnovations/laya` and 0.70. |
| `SEMANTIC_CACHE_ENABLED`, `SEMANTIC_CACHE_THRESHOLD`, `SEMANTIC_CACHE_TTL_SECONDS` | Default to true, 0.88 and 86400 seconds. |

Outside development, use distinct signing and admin secrets of at least 32 characters and a valid encryption key. Use HTTPS and configure trusted proxy forwarding for correct cookie security and IP limits. PostgreSQL and Redis ports bind to the host loopback interface.

## Local development

Use Python 3.11+, uv, Node.js 22 and npm. Start Redis and configure the database before running the backend. Always run the migration and API commands from the same directory when using relative SQLite paths.

```sh
uv sync --frozen
cd backend
uv run alembic upgrade head
uv run python -m app.seed
uv run uvicorn app.main:app --reload
```

The seed script may be repeated. It removes retired seed IDs and supplies estimated scores for initial routing. Replace those estimates and configure per-direction prices with measured values before relying on cost or quality comparisons. Legacy prices apply to both directions when separate rates are absent. Usage comes from provider metadata with a text token estimate from tiktoken when needed.

In another terminal, from the repository root, run the following commands. For a custom backend origin set `NEXT_PUBLIC_API_URL` in the frontend environment.

```sh
cd frontend
npm ci
npm run dev
```

## HTTP and streaming

All routes below have the prefix `/api/v1`. Send browser credentials with requests. The signed HttpOnly `chat_owner` cookie identifies a browser. Anyone with that cookie can use the linked credentials. Clearing it loses access. Personal keys are encrypted at rest. The API never returns the saved key.

| Route | Behavior |
| --- | --- |
| `GET /registry` | List active system models. |
| `POST /registry`, `DELETE /registry/{id}` | Require `X-Admin-Key`. A duplicate registration returns 409. Keep the admin secret out of browser code. |
| `GET /registry/personal`, `POST /registry/personal` | List or create browser-owned models. Send `provider`, `name` (model ID) and `api_key` when creating. |
| `POST /registry/personal/{id}/check`, `PATCH /registry/personal/{id}`, `DELETE /registry/personal/{id}` | Probe, replace the key or delete a saved model. |
| `GET /analytics/{report}` | Owner-scoped reports include `summary`, `routing-distribution`, `time-series` and `cost-by-provider`. |
| `POST /route/explain` | Score a supplied intent and budget without generating an answer. |
| `GET /health`, `GET /ready` | Process liveness and dependency status. Readiness returns 503 if SQL, Redis, embeddings or a system provider key is unavailable. |
| `POST /chat/stream` | Send a query and session ID. Add `manual_model_id` to bypass automatic selection. Optional `image` accepts a base64 JPEG or PNG data URL. Use automatic routing or a system model marked vision-capable. |

```sh
curl -N -H "Content-Type: application/json" -d '{"query":"Explain binary search","session_id":"demo"}' http://localhost:8000/api/v1/chat/stream
```

Check HTTP status before reading the stream. Successful requests use `text/event-stream`. Each frame has a JSON `data:` line followed by a blank line. Append token text, update the model label on fallback, surface errors and stop on done. An interrupted connection without done is incomplete. A cached meta event may include `cache_hit`, `match_type` and `similarity`.

```text
data: {"type":"meta","model":"primary"}

data: {"type":"token","token":"Hello"}

data: {"type":"fallback","fallback":true,"model":"backup","provider":"google"}

data: {"type":"error","error":"The stream was interrupted."}

data: {"type":"done"}

```

Fallback and error are optional. Personal requests never fall back to a system credential. Images bypass response caching. Stored conversation text, cached prompts and responses can contain sensitive data. Set operational retention and backup policies accordingly. Redis keeps recent context for 24 hours. SQL archives completed turns, and the sidebar uses browser local storage. Redis outages can trigger process-local memory fallback. In production the rate limiter rejects paid operations when Redis is unavailable.

## Verification

Run against isolated test databases and caches. The integration test needs model weights. The standard CI suite mocks the models. Run these commands from the repository root.

```sh
uv sync --frozen
uv run pytest backend/tests -m "not integration"
uv run pytest backend/tests -m integration
uvx ruff check backend
uvx mypy --ignore-missing-imports --follow-imports=skip backend/app/schemas backend/app/services/usage.py backend/app/services/browser_owner.py
uv run python backend/generate_types.py
cd frontend
npm ci
npm run lint
npx tsc --noEmit
```

Regenerate the browser-facing TypeScript types after API schema changes. Install Git hooks with `uvx pre-commit install`. CI builds the backend with `PRELOAD_MODELS=false` to avoid downloading weights. The default Docker build preloads both classifiers.

## Architecture

Tools, document retrieval, prompt optimization and evaluation live under `backend/app/experimental`. They are outside the chat path. There is no ingestion API.

```mermaid
flowchart TD
    UI[Next.js chat] --> API[FastAPI stream]
    API --> Owner[Signed browser owner and rate limits]
    Owner --> Chat[ChatOrchestrator]
    Chat <--> Memory[Memory store]
    Memory <--> Redis[(Redis recent context)]
    Memory <--> SQL[(PostgreSQL or SQLite)]
    Chat --> Mode{Request mode}
    Mode -->|Manual| Selected[System or owner model]
    Mode -->|Auto text| Exact[Exact cache in Redis]
    Exact -->|Miss| Semantic[Semantic cache in ChromaDB]
    Exact -->|Hit| SSE[Typed SSE]
    Semantic -->|Hit| SSE
    Semantic -->|Miss| Intent[Laya intent]
    Mode -->|Auto image| Vision[Require vision support]
    Vision --> Cost[Cost optimizer]
    Intent -->|Low confidence| Anchors[ChromaDB anchor voting]
    Intent -->|Confident| Cost
    Anchors --> Cost
    Cost --> Cap[Capability filter]
    SQL --> Cap
    Cap --> Score[Quality, latency and cost scoring]
    Score --> Rank[Candidate ranker]
    Rank --> Provider[Provider client]
    Selected --> Provider
    Provider --> SSE
    Provider --> Usage[Usage, outcomes and metrics]
    Usage --> SQL
    SSE --> UI
    Owner --> Reports[Owner analytics]
    Reports --> SQL
```

## License

The previous README listed MIT. This checkout has no standalone LICENSE file.
