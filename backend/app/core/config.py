import os
import secrets
from pathlib import Path
from typing import List, Optional
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# config.py lives at: backend/app/core/config.py
# .parent.parent.parent resolves to: backend/
BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
PROJECT_DIR = BACKEND_DIR.parent  # The workspace root (c:\acadamic-review-ai)
DEFAULT_DB_PATH = (BACKEND_DIR / "academic_review.db").resolve()

# On Render (production) there is no .env file — load from env vars only.
# Locally, load from the project-root .env file.
_ENV_FILE = str(PROJECT_DIR / ".env") if (PROJECT_DIR / ".env").exists() else None

# In production (Render) SQLite must live in /tmp (ephemeral but works for demos).
_PRODUCTION_DB = "/tmp/academic_review.db"

class Settings(BaseSettings):
    PROJECT_NAME: str = "AURELIA — Academic Review AI"
    API_V1_STR: str = "/api"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False  # Debug mode disabled for security

    # Database: persistent database required in production
    DB_URL: str = (
        f"sqlite:///{_PRODUCTION_DB}"
        if os.environ.get("ENVIRONMENT") == "production"
        else f"sqlite:///{DEFAULT_DB_PATH}"
    )

    ALLOW_EPHEMERAL_STORAGE: bool = False

    @field_validator("DB_URL", mode="before")
    @classmethod
    def normalize_db_url(cls, v):
        url = v or os.environ.get("DB_URL")
        if url and isinstance(url, str):
            if url.startswith("postgres://"):
                return "postgresql://" + url[len("postgres://"):]
            return url
        return v

    # JWT Authentication & Security
    JWT_SECRET: str = os.environ.get("JWT_SECRET") or os.environ.get("SECRET_KEY") or "aurelia-dev-sec-4f8e21a9c3d7b5601249e0f63a8d1b5c7e92"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRATION_HOURS: int = 24
    GOOGLE_CLIENT_ID: Optional[str] = None
    ADMIN_EMAIL: Optional[str] = None
    ADMIN_PASSWORD: Optional[str] = None

    @model_validator(mode="after")
    def validate_production_settings(self):
        env = self.ENVIRONMENT.lower()
        if env == "production":
            # 1. Validate JWT_SECRET
            secret = self.JWT_SECRET
            insecure_markers = ["dev", "replace", "secret", "default", "4f8e21a9c3d7b5601249e0f63a8d1b5c7e92"]
            is_insecure = any(marker in secret.lower() for marker in insecure_markers) if secret else True
            if not secret or len(secret) < 32 or is_insecure:
                raise ValueError(
                    "Production requires a strong, random JWT_SECRET environment variable "
                    "(minimum 32 characters). Insecure default, development fallback, or missing secret is forbidden."
                )

            # 2. Validate DEBUG
            if self.DEBUG:
                raise ValueError("DEBUG mode cannot be enabled in production.")

            # 3. Validate DB_URL
            allow_ephemeral = self.ALLOW_EPHEMERAL_STORAGE or (
                os.environ.get("ALLOW_EPHEMERAL_STORAGE", "").lower() in ("1", "true", "yes")
            )
            if not allow_ephemeral:
                url_str = str(self.DB_URL)
                if not url_str or "/tmp" in url_str or ("academic_review.db" in url_str and not os.environ.get("DB_URL")):
                    raise ValueError(
                        "Production requires an explicitly configured persistent database (DB_URL). "
                        "Ephemeral defaults (/tmp or unconfigured SQLite) cannot silently be used in production. "
                        "Set DB_URL to a persistent database (e.g. PostgreSQL 'postgresql://...' or persistent disk volume), "
                        "or set ALLOW_EPHEMERAL_STORAGE=true if running ephemeral test containers."
                    )

            # 4. Validate Supabase settings when STORAGE_BACKEND is supabase
            if self.STORAGE_BACKEND == "supabase":
                if not self.SUPABASE_URL or not self.SUPABASE_SERVICE_ROLE_KEY:
                    raise ValueError(
                        "STORAGE_BACKEND is set to 'supabase' but SUPABASE_URL or "
                        "SUPABASE_SERVICE_ROLE_KEY is missing."
                    )
        return self

    # CORS settings: static defaults + runtime-injectable extras
    # Set CORS_EXTRA_ORIGINS in .env as a comma-separated list of URLs to
    # add production / Vercel / staging origins without touching code.
    # Example: CORS_EXTRA_ORIGINS=https://aurelia-abc123.vercel.app,https://yourdomain.com
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        # Production frontend
        "https://aurelia-d769.vercel.app",
    ]

    # Comma-separated extra origins injected via environment (e.g. Vercel URLs)
    CORS_EXTRA_ORIGINS: str = ""
    ALLOW_LOCALHOST_IN_PRODUCTION: bool = False

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v):
        """Accept either a list or a comma-separated string."""
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    def get_all_cors_origins(self) -> List[str]:
        """Return static defaults merged with any CORS_EXTRA_ORIGINS.
        In production, localhost and loopback origins are excluded by default
        unless ALLOW_LOCALHOST_IN_PRODUCTION is explicitly set to True.
        """
        extra = [o.strip() for o in self.CORS_EXTRA_ORIGINS.split(",") if o.strip()]
        all_origins = self.CORS_ORIGINS + extra
        if self.ENVIRONMENT.lower() == "production" and not getattr(self, "ALLOW_LOCALHOST_IN_PRODUCTION", False):
            filtered = [
                origin for origin in all_origins
                if not any(lh in origin for lh in ("localhost", "127.0.0.1", "0.0.0.0"))
            ]
            return list(dict.fromkeys(filtered))
        return list(dict.fromkeys(all_origins))

    # Production-Safe Persistent Document Storage (Phase 6 & Phase 9)
    STORAGE_BACKEND: str = os.environ.get("STORAGE_BACKEND", "local")  # local | supabase | volume
    STORAGE_DIR: Path = (
        Path(os.environ.get("STORAGE_DIR", "/var/data/aurelia/storage"))
        if os.environ.get("ENVIRONMENT") == "production" and os.environ.get("STORAGE_DIR")
        else (Path(os.environ.get("STORAGE_DIR")) if os.environ.get("STORAGE_DIR") else BACKEND_DIR / "storage")
    )
    UPLOAD_DIR: Path = (
        Path(os.environ.get("UPLOAD_DIR"))
        if os.environ.get("UPLOAD_DIR")
        else STORAGE_DIR / "uploads"
    )
    TEMP_PROCESSING_DIR: Path = (
        Path(os.environ.get("TEMP_PROCESSING_DIR", "/tmp/aurelia_proc"))
        if os.environ.get("ENVIRONMENT") == "production"
        else BACKEND_DIR / "storage" / "temp"
    )
    MAX_UPLOAD_SIZE_BYTES: int = 25 * 1024 * 1024  # 25MB limit
    ALLOWED_EXTENSIONS: List[str] = [".pdf", ".docx", ".txt"]

    # Supabase Cloud Storage Configuration (Phase 9)
    SUPABASE_URL: Optional[str] = None
    SUPABASE_SERVICE_ROLE_KEY: Optional[str] = None
    SUPABASE_STORAGE_BUCKET: str = "aurelia-documents"

    # Database Connection Pool Settings (PostgreSQL / Supabase / Cloud Run)
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 5
    DB_POOL_RECYCLE: int = 300

    # Cloud Run synchronous analysis option (prevents scale-to-zero interruption)
    AURELIA_SYNC_ANALYSIS: bool = False

    # Rate Limiting
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_WINDOW_SECONDS: int = 60
    RATE_LIMIT_LOGIN_PER_MINUTE: int = int(os.environ.get("RATE_LIMIT_LOGIN_PER_MINUTE", "300"))
    RATE_LIMIT_AI_PER_MINUTE: int = 10
    RATE_LIMIT_GENERAL_PER_MINUTE: int = 120

    # LLM config
    LLM_PROVIDER: str = "openrouter"
    LLM_API_KEY: Optional[str] = None
    LLM_ENDPOINT: Optional[str] = "https://api.openai.com/v1/completions"
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-2.5-flash"

    # OpenRouter LLM Gateway Configuration
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    OPENROUTER_API_KEY_1: Optional[str] = None
    OPENROUTER_API_KEY_2: Optional[str] = None
    OPENROUTER_API_KEY_3: Optional[str] = None
    OPENROUTER_API_KEY_4: Optional[str] = None
    OPENROUTER_PRIMARY_MODEL: str = "meta-llama/llama-3.1-8b-instruct:free"
    OPENROUTER_FALLBACK_MODEL_1: str = "mistralai/mistral-7b-instruct:free"
    OPENROUTER_FALLBACK_MODEL_2: str = "google/gemma-3-12b-it:free"
    OPENROUTER_MAX_RETRIES: int = 2

    # Tavily Web Search Configuration
    TAVILY_BASE_URL: str = "https://api.tavily.com"
    TAVILY_API_KEY_1: Optional[str] = None
    TAVILY_API_KEY_2: Optional[str] = None
    TAVILY_API_KEY_3: Optional[str] = None
    TAVILY_MAX_RETRIES: int = 2

    # Common AI Timeout
    AI_TIMEOUT_SECONDS: int = 60

    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore"
    )

settings = Settings()
