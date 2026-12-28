"""Typed application settings loaded safely from the repository root .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

# Resolve repository root regardless of whether uvicorn/alembic runs from root or backend/
REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ENV_FILE = REPO_ROOT / ".env"


class Settings(BaseSettings):
    """Application settings with strict validation and safe local-first defaults."""

    model_config = SettingsConfigDict(
        env_file=str(DEFAULT_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    # Application
    APP_NAME: str = "EvalGuard AI"
    APP_ENV: Literal["development", "test", "staging", "production"] = "development"
    APP_HOST: str = "127.0.0.1"
    APP_PORT: int = 8000
    APP_SECRET_KEY: str = Field(..., min_length=16, repr=False)
    FRONTEND_URL: str = "http://127.0.0.1:5173"
    CORS_ORIGINS: str = "http://127.0.0.1:5173,http://localhost:5173"
    API_V1_PREFIX: str = "/api/v1"

    # Database (MySQL 8)
    MYSQL_HOST: str = "127.0.0.1"
    MYSQL_PORT: int = 3306
    MYSQL_DATABASE: str = "evalguard"
    MYSQL_USER: str = "evalguard_app"
    MYSQL_PASSWORD: str = Field(..., min_length=1, repr=False)
    DB_POOL_SIZE: int = Field(default=5, ge=1, le=50)
    DB_MAX_OVERFLOW: int = Field(default=10, ge=0, le=50)
    DB_POOL_RECYCLE_SECONDS: int = Field(default=1800, ge=60)

    # Authentication
    JWT_SECRET: str = Field(..., min_length=16, repr=False)
    JWT_ALGORITHM: Literal["HS256"] = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, ge=1, le=120)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, ge=1, le=90)
    REFRESH_COOKIE_NAME: str = "evalguard_refresh_token"
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"
    LOGIN_RATE_LIMIT_MAX_ATTEMPTS: int = Field(default=10, ge=1, le=100)
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=60, ge=10, le=3600)

    # Optional provider placeholders (unused in Phase 1; never logged)
    GROQ_API_KEY: str = Field(default="", repr=False)
    GROQ_MODEL: str = ""
    GOOGLE_API_KEY: str = Field(default="", repr=False)
    GEMINI_MODEL: str = ""

    # Feature flags & target integration
    ENABLE_LIVE_EVAL: bool = False
    ENABLE_LIVE_JUDGE: bool = False
    ENABLE_FINSIGHT_LIVE: bool = False
    FINSIGHT_BASE_URL: str = ""
    FINSIGHT_ACCESS_TOKEN: str = Field(default="", repr=False)
    FINSIGHT_CONNECT_TIMEOUT_SECONDS: float = Field(default=5.0, ge=1.0, le=30.0)
    FINSIGHT_RESEARCH_TIMEOUT_SECONDS: float = Field(default=60.0, ge=5.0, le=300.0)
    FINSIGHT_MAX_POLL_ATTEMPTS: int = Field(default=20, ge=1, le=120)
    FINSIGHT_POLL_INTERVAL_SECONDS: float = Field(default=1.0, ge=0.1, le=10.0)

    # Storage & runtime limits (preserved from Phase 0)
    ARTIFACT_DIR: str = "./storage/artifacts"
    CHECKPOINT_PATH: str = "./storage/checkpoints/langgraph.sqlite"
    MAX_CASES_PER_RUN: int = 50
    MAX_CONCURRENT_CASES: int = 1
    REQUEST_TIMEOUT_SECONDS: int = 30
    MAX_RETRIES: int = 1
    MAX_LIVE_MODEL_CALLS: int = 20
    MAX_RUN_SECONDS: int = 300
    MAX_RUN_COST_USD: float = 0.0
    RAW_RETENTION_DAYS: int = 30

    # Dataset import safety limits (Phase 2)
    IMPORT_MAX_FILE_BYTES: int = Field(default=2 * 1024 * 1024, ge=1024, le=20 * 1024 * 1024)
    IMPORT_MAX_ROWS: int = Field(default=500, ge=1, le=5000)
    IMPORT_MAX_CASES: int = Field(default=500, ge=1, le=5000)
    IMPORT_MAX_FIELD_CHARS: int = Field(default=10000, ge=100, le=100000)
    IMPORT_MAX_JSON_CHARS: int = Field(default=50000, ge=256, le=250000)

    @field_validator("CORS_ORIGINS")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        origins = [item.strip() for item in value.split(",") if item.strip()]
        if not origins:
            raise ValueError("CORS_ORIGINS must specify at least one explicit origin.")
        for origin in origins:
            if origin == "*":
                raise ValueError("Wildcard CORS origin '*' is not permitted.")
            if not (origin.startswith("http://") or origin.startswith("https://")):
                raise ValueError(f"Invalid CORS origin format: {origin}")
        return ",".join(origins)

    @property
    def cors_origins_list(self) -> list[str]:
        return [item.strip() for item in self.CORS_ORIGINS.split(",") if item.strip()]

    @property
    def effective_cookie_secure(self) -> bool:
        """Enforce Secure cookies in production even if COOKIE_SECURE is left false."""
        if self.APP_ENV == "production":
            return True
        return self.COOKIE_SECURE

    @property
    def sqlalchemy_database_url(self) -> URL:
        """Build the MySQL SQLAlchemy URL safely without string interpolation."""
        return URL.create(
            drivername="mysql+pymysql",
            username=self.MYSQL_USER,
            password=self.MYSQL_PASSWORD,
            host=self.MYSQL_HOST,
            port=self.MYSQL_PORT,
            database=self.MYSQL_DATABASE,
            query={"charset": "utf8mb4"},
        )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()  # type: ignore[call-arg]
