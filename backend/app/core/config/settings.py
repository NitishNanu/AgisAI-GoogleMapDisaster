"""
AegisAI Application Configuration.

Uses Pydantic v2 BaseSettings for strict, typed environment variable loading.
All settings are validated at startup — missing required vars raise immediately.
"""


from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    """
    Production Application Configuration using Pydantic v2 BaseSettings.
    Loads and validates environment variables from .env file.
    All config is immutable after startup — treat as read-only.
    """

    # ----------------------------------------------------------------
    # Application Metadata
    # ----------------------------------------------------------------
    PROJECT_NAME: str = "AegisAI - Disaster Response & Digital Twin Platform"
    VERSION: str = "1.0.0"
    API_V1: str = "/api/v1"
    DEBUG: bool = False
    ENVIRONMENT: str = "development"  # development | staging | production

    # ----------------------------------------------------------------
    # Security & Authentication
    # ----------------------------------------------------------------
    SECRET_KEY: str = Field(
        ...,  # H6 FIX: No default — must be set via SECRET_KEY env var.
        min_length=32,
        description="HMAC signing key for JWT tokens. Min 32 chars. Set via env var only.",
    )
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    INITIAL_ADMIN_EMAIL: str | None = Field(default=None, description="Bootstrap admin email from env")
    INITIAL_ADMIN_PASSWORD: str | None = Field(default=None, description="Bootstrap admin password from env")

    # ----------------------------------------------------------------
    # PostgreSQL Database
    # ----------------------------------------------------------------
    POSTGRES_SERVER: str = Field(default="localhost")
    POSTGRES_PORT: int = Field(default=5432)
    POSTGRES_DB: str = Field(default="aegisai_db")
    POSTGRES_USER: str = Field(default="postgres")
    POSTGRES_PASSWORD: str = Field(default="postgres")

    # Connection pool settings — tuned for production load
    DATABASE_POOL_SIZE: int = 20
    DATABASE_MAX_OVERFLOW: int = 10
    DATABASE_POOL_TIMEOUT: int = 30
    DATABASE_POOL_RECYCLE: int = 1800  # Recycle connections every 30 min
    DATABASE_POOL_PRE_PING: bool = True  # Validate connections before use

    # ----------------------------------------------------------------
    # Redis — Cache & Pub/Sub
    # ----------------------------------------------------------------
    REDIS_HOST: str = Field(default="localhost")
    REDIS_PORT: int = Field(default=6379)
    REDIS_DB: int = Field(default=0)
    REDIS_PASSWORD: str = Field(default="")
    REDIS_TTL_SECONDS: int = 300  # Default cache TTL: 5 minutes

    # ----------------------------------------------------------------
    # RabbitMQ — Async Event Bus
    # ----------------------------------------------------------------
    RABBITMQ_HOST: str = Field(default="localhost")
    RABBITMQ_PORT: int = Field(default=5672)
    RABBITMQ_USER: str = Field(default="guest")
    RABBITMQ_PASSWORD: str = Field(default="guest")
    RABBITMQ_VHOST: str = Field(default="/")
    RABBITMQ_EXCHANGE: str = Field(default="aegisai.events")

    # ----------------------------------------------------------------
    # Ollama AI Engine
    # ----------------------------------------------------------------
    OLLAMA_BASE_URL: str = Field(default="http://localhost:11434")
    OLLAMA_MODEL: str = Field(default="llama3.2:3b")
    OLLAMA_TIMEOUT_SECONDS: int = 60
    OLLAMA_MAX_RETRIES: int = 2

    # ----------------------------------------------------------------
    # OSRM Routing Engine
    # ----------------------------------------------------------------
    OSRM_BASE_URL: str = Field(default="https://router.project-osrm.org")
    OSRM_TIMEOUT_SECONDS: float = 1.0

    # ----------------------------------------------------------------
    # Simulation Engine
    # ----------------------------------------------------------------
    SIMULATION_TICK_INTERVAL_SECONDS: int = 10
    SIMULATION_AUTO_START: bool = False  # Disabled by default in production
    SIMULATION_MAX_EVENT_LOG_SIZE: int = 1000

    # ----------------------------------------------------------------
    # CORS Configuration
    # ----------------------------------------------------------------
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # ----------------------------------------------------------------
    # Rate Limiting
    # ----------------------------------------------------------------
    RATE_LIMIT_DEFAULT: str = "100/minute"
    RATE_LIMIT_AUTH: str = "20/minute"
    RATE_LIMIT_AI: str = "20/minute"

    # ----------------------------------------------------------------
    # Live Field Intelligence & Escalation Proposals
    # ----------------------------------------------------------------
    FIELD_INTEL_UNVERIFIED_WEIGHT: float = Field(default=0.35, ge=0.0, le=1.0)
    FIELD_INTEL_HALF_LIFE_MINUTES: float = Field(default=45.0, gt=1.0)
    FIELD_INTEL_DEDUP_WINDOW_SECONDS: int = Field(default=120, ge=0)
    ESCALATION_MIN_UPDATES: int = Field(default=2, ge=1)
    ESCALATION_WINDOW_MINUTES: int = Field(default=15, ge=1)
    ESCALATION_PEOPLE_PCT_INCREASE: float = Field(default=50.0, ge=1.0)
    AGENT_REGEN_DEBOUNCE_SECONDS: int = Field(default=15, ge=0)
    INCIDENT_UPDATE_RATE_LIMIT: str = "10/minute"
    INCIDENT_UPDATE_MAX_MESSAGE_LENGTH: int = Field(default=1500, ge=100, le=5000)

    model_config = SettingsConfigDict(
        env_file=(".env", "backend/.env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: object) -> list[str]:
        """Parse CORS origins strictly from comma-separated string or list without wildcards."""
        origins: list[str] = []
        if isinstance(v, str):
            origins = [origin.strip() for origin in v.split(",") if origin.strip()]
        elif isinstance(v, (list, tuple, set)):
            origins = [str(origin).strip() for origin in v if str(origin).strip()]

        cleaned = [o for o in origins if o != "*"]
        return cleaned or ["http://localhost:5173", "http://127.0.0.1:5173"]

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "AppSettings":
        env = (self.ENVIRONMENT or "").lower()
        if env not in ("development", "test", "testing"):
            placeholder_patterns = [
                "CHANGE_THIS",
                "PLACEHOLDER",
                "DEFAULT",
            ]
            if any(p in self.SECRET_KEY.upper() for p in placeholder_patterns):
                raise ValueError(
                    f"Insecure placeholder SECRET_KEY not allowed in {self.ENVIRONMENT} environment."
                )

            if self.POSTGRES_PASSWORD in ("postgres", "password", "aegis_password", ""):
                raise ValueError(
                    f"Default or empty POSTGRES_PASSWORD not allowed in {self.ENVIRONMENT} environment."
                )

            if self.RABBITMQ_PASSWORD in ("guest", "password", ""):
                raise ValueError(
                    f"Default or empty RABBITMQ_PASSWORD not allowed in {self.ENVIRONMENT} environment."
                )
        return self

    @property
    def DATABASE_URL(self) -> str:
        """Constructs the synchronous PostgreSQL connection URL."""
        return (
            f"postgresql+psycopg2://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @property
    def ASYNC_DATABASE_URL(self) -> str:
        """Constructs the async-compatible PostgreSQL connection URL."""
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @property
    def REDIS_URL(self) -> str:
        """Constructs the Redis connection URL."""
        if self.REDIS_PASSWORD:
            return f"redis://:{self.REDIS_PASSWORD}@{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"
        return f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"

    @property
    def RABBITMQ_URL(self) -> str:
        """Constructs the RabbitMQ AMQP connection URL."""
        return (
            f"amqp://{self.RABBITMQ_USER}:{self.RABBITMQ_PASSWORD}"
            f"@{self.RABBITMQ_HOST}:{self.RABBITMQ_PORT}{self.RABBITMQ_VHOST}"
        )


settings = AppSettings()
