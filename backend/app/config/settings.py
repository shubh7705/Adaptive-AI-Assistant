from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional

class Settings(BaseSettings):
    # App Config
    APP_NAME: str = "Adaptive Chat AI"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    ENVIRONMENT: str = "development"

    # Database (PostgreSQL)
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/adaptivechat"

    # Redis (Caching and Memory)
    REDIS_URL: str = "redis://localhost:6379/0"

    # JWT Authentication
    JWT_SECRET_KEY: str = "default_secret_key"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    CORS_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
    ]
    ADMIN_EMAILS: list[str] = []

    # AI Provider API Keys
    OPENROUTER_API_KEY: Optional[str] = None
    MODEL_KEY_ENCRYPTION_KEY: Optional[SecretStr] = None
    GOOGLE_API_KEY: Optional[str] = None
    OPENAI_API_KEY: Optional[str] = None
    DEEPSEEK_API_KEY: Optional[str] = None
    QWEN_API_KEY: Optional[str] = None
    GROQ_API_KEY: Optional[str] = None
    
    # LangChain / LangGraph tracing (Optional)
    LANGCHAIN_TRACING_V2: str = "false"
    LANGCHAIN_API_KEY: Optional[str] = None
    LANGCHAIN_PROJECT: str = "AdaptiveChatAI"

    # Routing engine tuning
    ROUTING_CACHE_TTL_SECONDS: int = 10        # How long benchmark/metric feature data is cached
    CIRCUIT_BREAKER_ERROR_THRESHOLD: float = 0.20  # Models above this error_rate are excluded
    BANDIT_EPSILON: float = 0.10               # Exploration rate for epsilon-greedy candidate ranker
    MIN_PASSWORD_LENGTH: int = 8

    # Laya System 1 Decision Model configuration
    LAYA_ENABLED: bool = True
    LAYA_CONFIDENCE_THRESHOLD: float = 0.70    # Confidence cutoff below which embedding anchors are used
    LAYA_MODEL_NAME: str = "convaiinnovations/laya"

    # Semantic Cache configuration
    SEMANTIC_CACHE_ENABLED: bool = True
    SEMANTIC_CACHE_THRESHOLD: float = 0.88     # Cosine similarity threshold for cache hits (0.88-0.90)
    SEMANTIC_CACHE_TTL_SECONDS: int = 86400    # Default TTL for cached responses (24 hours)

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @field_validator("CORS_ORIGINS", "ADMIN_EMAILS", mode="before")
    @classmethod
    def parse_csv_list(cls, value):
        """Accept either a JSON list or the comma-separated form used in .env."""
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("DEBUG", mode="before")
    @classmethod
    def parse_debug_flag(cls, value):
        # Some hosting environments set DEBUG=release/development rather than a boolean.
        if isinstance(value, str) and value.lower() in {"release", "production", "prod"}:
            return False
        if isinstance(value, str) and value.lower() in {"development", "dev"}:
            return True
        return value

settings = Settings()
