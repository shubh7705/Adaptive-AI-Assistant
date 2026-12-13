import secrets
from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict, NoDecode
from typing import Annotated
import json
from typing import Optional

class Settings(BaseSettings):
    # App Config
    APP_NAME: str = "Adaptive Chat AI"
    DEFAULT_MODEL: str = "gemini-2.5-flash"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    ENVIRONMENT: str = "development"

    # Database (PostgreSQL)
    DATABASE_URL: str = "sqlite+aiosqlite:///./adaptivechat.db"

    # Redis (Caching and Memory)
    REDIS_URL: str = "redis://localhost:6379/0"

    ADMIN_API_KEY: SecretStr | None = None
    COOKIE_SECRET: SecretStr = SecretStr(secrets.token_hex(32))
    POSTGRES_PASSWORD: SecretStr | None = None
    CHAT_PER_MINUTE: int = 30
    PROBES_PER_MINUTE: int = 15
    CORS_ORIGINS: Annotated[list[str], NoDecode] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
    ]


    # AI Provider API Keys
    OPENROUTER_API_KEY: Optional[SecretStr] = None
    MODEL_KEY_ENCRYPTION_KEY: Optional[SecretStr] = None
    GOOGLE_API_KEY: Optional[SecretStr] = None
    OPENAI_API_KEY: Optional[SecretStr] = None
    DEEPSEEK_API_KEY: Optional[SecretStr] = None
    QWEN_API_KEY: Optional[SecretStr] = None
    GROQ_API_KEY: Optional[SecretStr] = None
    
    # LangChain / LangGraph tracing (Optional)
    LANGCHAIN_TRACING_V2: str = "false"
    LANGCHAIN_API_KEY: Optional[SecretStr] = None
    LANGCHAIN_PROJECT: str = "Adaptive Chat AI"

    # Routing engine tuning
    ROUTING_CACHE_TTL_SECONDS: int = 10        # How long benchmark/metric feature data is cached
    CIRCUIT_BREAKER_ERROR_THRESHOLD: float = 0.20  # Models above this error_rate are excluded
    BANDIT_EPSILON: float = 0.10               # Exploration rate for epsilon-greedy candidate ranker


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
        env_ignore_empty=True,
        env_file_encoding="utf-8",
        hide_input_in_errors=True, extra="ignore"
    )

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_csv_list(cls, value):
        """Accept either a JSON list or the comma-separated form used in .env."""
        if isinstance(value, str):
            if value.lstrip().startswith("["):
                return json.loads(value)
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    def validate_deployment(self):
        if self.ENVIRONMENT == "development":
            return
        from sqlalchemy.engine import make_url
        from cryptography.fernet import Fernet
        for name in ("COOKIE_SECRET", "ADMIN_API_KEY", "MODEL_KEY_ENCRYPTION_KEY"):
            value = getattr(self, name)
            if (name not in self.model_fields_set or not value or len(value.get_secret_value()) < 32
                    or value.get_secret_value().lower().startswith(("change", "default", "your_", "super-secret"))):
                raise RuntimeError(f"Configure a strong {name}")
        if self.ADMIN_API_KEY == self.COOKIE_SECRET:
            raise RuntimeError("Use distinct admin and signing secrets")
        try:
            Fernet(self.MODEL_KEY_ENCRYPTION_KEY.get_secret_value())
        except Exception:
            raise RuntimeError("Invalid model encryption key") from None
        url = make_url(self.DATABASE_URL)
        passwords = [url.password] if url.get_backend_name() == "postgresql" else []
        if self.POSTGRES_PASSWORD:
            passwords.append(self.POSTGRES_PASSWORD.get_secret_value())
        if any(not pwd or len(pwd) < 12 or pwd.startswith(("change_me", "password")) for pwd in passwords):
            raise RuntimeError("Configure a strong PostgreSQL password")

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
