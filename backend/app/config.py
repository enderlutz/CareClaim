"""
Application configuration loaded from environment variables.
Uses Pydantic Settings for validation and type coercion.
"""
from functools import lru_cache
from typing import List, Optional

from pydantic import AnyHttpUrl, Field, validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ───────────────────────────────────────────────────────
    APP_ENV: str = Field(default="development")
    APP_NAME: str = Field(default="ARIA")
    APP_VERSION: str = Field(default="1.0.0")
    SECRET_KEY: str = Field(default="dev-secret-key-change-in-production")
    DEBUG: bool = Field(default=False)
    ALLOWED_ORIGINS: str = Field(default="http://localhost:3000")

    @property
    def allowed_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",")]

    # ── Database ──────────────────────────────────────────────────────────
    DATABASE_URL: str = Field(
        default="postgresql+asyncpg://aria:ariapassword@localhost:5432/aria_db"
    )
    DATABASE_URL_SYNC: Optional[str] = Field(default=None)
    POSTGRES_USER: str = Field(default="aria")
    POSTGRES_PASSWORD: str = Field(default="ariapassword")
    POSTGRES_DB: str = Field(default="aria_db")
    POSTGRES_HOST: str = Field(default="localhost")
    POSTGRES_PORT: int = Field(default=5432)

    # ── Redis / Celery ────────────────────────────────────────────────────
    REDIS_URL: str = Field(default="redis://localhost:6379/0")
    CELERY_BROKER_URL: str = Field(default="redis://localhost:6379/0")
    CELERY_RESULT_BACKEND: str = Field(default="redis://localhost:6379/1")

    # ── AI Provider ───────────────────────────────────────────────────────
    # Set USE_BEDROCK=true to route all Claude calls through AWS Bedrock.
    # Bedrock is covered by the standard AWS HIPAA BAA at no extra cost.
    # Set USE_BEDROCK=false (or omit) to use Anthropic's API directly.
    USE_BEDROCK: bool = Field(default=True)
    ANTHROPIC_API_KEY: str = Field(default="")   # Only needed when USE_BEDROCK=false
    ANTHROPIC_MODEL: str = Field(default="claude-sonnet-4-6")
    ANTHROPIC_MAX_TOKENS: int = Field(default=4096)

    # ── AWS Cognito (Authentication) ────────────────────────────────────────────────
    # User Pool ID and region used to build the JWKS URL and validate token issuer.
    COGNITO_USER_POOL_ID: str = Field(default="")
    COGNITO_CLIENT_ID: str = Field(default="")   # App client ID (used for ID token audience)
    COGNITO_REGION: str = Field(default="us-east-1")

    @property
    def cognito_issuer(self) -> str:
        """Cognito JWT issuer URL derived from region + user pool ID."""
        return f"https://cognito-idp.{self.COGNITO_REGION}.amazonaws.com/{self.COGNITO_USER_POOL_ID}"

    @property
    def cognito_jwks_url(self) -> str:
        """Cognito JWKS endpoint for public key retrieval."""
        return f"{self.cognito_issuer}/.well-known/jwks.json"

    # ── Waystar Clearinghouse ─────────────────────────────────────────────
    WAYSTAR_API_KEY: str = Field(default="")
    WAYSTAR_BASE_URL: str = Field(default="https://api.waystar.com/v1")
    WAYSTAR_SUBMITTER_ID: str = Field(default="")
    WAYSTAR_USERNAME: str = Field(default="")
    WAYSTAR_PASSWORD: str = Field(default="")

    # ── Change Healthcare ─────────────────────────────────────────────────
    CHANGEHC_API_KEY: str = Field(default="")
    CHANGEHC_BASE_URL: str = Field(default="https://api.changehealthcare.com/medicalnetwork/v1")

    # ── AWS ───────────────────────────────────────────────────────────────
    AWS_ACCESS_KEY_ID: str = Field(default="")
    AWS_SECRET_ACCESS_KEY: str = Field(default="")
    AWS_REGION: str = Field(default="us-east-1")
    S3_BUCKET: str = Field(default="aria-documents-dev")
    S3_BUCKET_ERA: str = Field(default="aria-era-files-dev")
    S3_BUCKET_EXPORTS: str = Field(default="aria-exports-dev")
    AWS_SES_FROM_EMAIL: str = Field(default="noreply@careclaim.ai")

    # ── FHIR ──────────────────────────────────────────────────────────────
    FHIR_BASE_URL: str = Field(default="")
    FHIR_CLIENT_ID: str = Field(default="")
    FHIR_CLIENT_SECRET: str = Field(default="")
    FHIR_TOKEN_URL: str = Field(default="")
    FHIR_SCOPE: str = Field(default="launch/patient patient/*.read openid fhirUser")

    # ── Email / SMTP ──────────────────────────────────────────────────────
    SMTP_HOST: str = Field(default="smtp.gmail.com")
    SMTP_PORT: int = Field(default=587)
    SMTP_USER: str = Field(default="")
    SMTP_PASSWORD: str = Field(default="")
    SMTP_TLS: bool = Field(default=True)

    # ── Development ───────────────────────────────────────────────────────
    # When DEBUG=true and a user's JWT has no agency_id claim, fall back to this
    # agency so developers can test without setting up Cognito custom attributes.
    DEV_AGENCY_ID: str = Field(default="00000000-0000-0000-0000-000000000001")

    # ── Feature Flags ─────────────────────────────────────────────────────
    ENABLE_AUTO_SUBMISSION: bool = Field(default=False)
    ENABLE_AUTO_APPEALS: bool = Field(default=False)
    MIN_CONFIDENCE_AUTO_APPROVE: float = Field(default=0.95)
    DENIAL_RISK_THRESHOLD: float = Field(default=0.70)

    # ── Logging ───────────────────────────────────────────────────────────
    LOG_LEVEL: str = Field(default="INFO")
    LOG_FORMAT: str = Field(default="json")
    SENTRY_DSN: Optional[str] = Field(default=None)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()


# Module-level settings instance for convenience
settings = get_settings()
