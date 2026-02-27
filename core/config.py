"""Application configuration with environment variable management and validation."""

from typing import Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from version import __version__


class Settings(BaseSettings):
    """Application settings with proper environment variable management."""

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=False,
        extra="ignore",
    )

    # ==================== API Settings ====================
    app_name: str = "Legalmind API"
    app_version: str = __version__
    api_prefix: str = "/api"

    # Swagger / OpenAPI documentation endpoints.  Set to ``None`` to disable.
    docs_url: Optional[str] = Field(default="/docs", description="Swagger UI path")
    redoc_url: Optional[str] = Field(default="/redoc", description="ReDoc UI path")
    openapi_url: Optional[str] = Field(default="/openapi.json", description="OpenAPI schema JSON path")

    # ==================== API Versioning Settings ====================
    # URL path versioning strategy: /api/v1, /api/v2, etc.
    supported_api_versions: list[str] = ["v1", "v2"]
    current_api_version: str = "v2"  # Recommended version for new integrations
    default_api_version: str = "v1"  # For backward compatibility
    deprecation_date_v1: Optional[str] = Field(
        default=None, description="Date when v1 will be sunset (YYYY-MM-DD)"
    )
    deprecation_date_v2: Optional[str] = Field(
        default=None, description="Date when v2 will be sunset (YYYY-MM-DD)"
    )

    # ==================== Server Settings ====================
    host: str = Field(default="0.0.0.0", validation_alias="HOST")
    port: int = Field(default=8000, validation_alias="PORT")
    environment: str = Field(
        default="development",
        validation_alias="ENVIRONMENT",
        description="Environment: development, staging, production",
    )

    # ==================== CORS Settings   ====================
    cors_origins_str: str = Field(
        default="http://localhost:3000,http://localhost:3001,http://45.13.59.75",
        validation_alias="CORS_ORIGINS",
    )

    @property
    def cors_origins(self) -> list[str]:
        """Parse CORS origins from comma-separated string."""
        return [origin.strip() for origin in self.cors_origins_str.split(",")]

    # ==================== Database Settings ====================
    database_url: str = Field(
        default="",
        validation_alias="DATABASE_URL",
    )

    # ==================== Redis Settings ====================
    redis_url: Optional[str] = Field(
        default=None,
        validation_alias="REDIS_URL",
        description="Redis URL for caching (optional, caching disabled if not set)",
    )

    # ==================== JWT Authentication Settings ====================
    secret_key: str = Field(
        default="dev-secret-key-change-in-production",
        validation_alias="SECRET_KEY",
    )
    algorithm: str = Field(default="HS256", validation_alias="ALGORITHM")
    access_token_expire_minutes: int = Field(
        default=43200, validation_alias="ACCESS_TOKEN_EXPIRE_MINUTES"
    )

    # ==================== OAuth Settings ====================
    google_client_id: Optional[str] = Field(default=None, validation_alias="GOOGLE_CLIENT_ID")

    # ==================== Auth0 Settings ====================
    auth0_domain: Optional[str] = Field(
        default=None,
        validation_alias="AUTH0_DOMAIN",
        description="Auth0 tenant domain (e.g., tenant.auth0.com)",
    )
    auth0_client_id: Optional[str] = Field(
        default=None,
        validation_alias="AUTH0_CLIENT_ID",
        description="Auth0 application client ID",
    )
    auth0_client_secret: Optional[str] = Field(
        default=None,
        validation_alias="AUTH0_CLIENT_SECRET",
        description="Auth0 application client secret",
    )
    auth0_audience: Optional[str] = Field(
        default=None,
        validation_alias="AUTH0_AUDIENCE",
        description="Auth0 API audience identifier",
    )
    auth0_enabled: bool = Field(
        default=False,
        validation_alias="AUTH0_ENABLED",
        description="Enable Auth0 authentication",
    )

    # ==================== LLM & External Services ====================
    # REQUIRED: Mistral AI API Key for embeddings
    mistral_api_key: str = Field(
        default="",
        validation_alias="MISTRAL_API_KEY",
        description="Required for text embeddings. Get from: https://console.mistral.ai/",
    )

    # REQUIRED: Anthropic API Key for Claude LLM
    anthropic_api_key: str = Field(
        default="",
        validation_alias="ANTHROPIC_API_KEY",
        description="Required for LLM interactions. Get from: https://console.anthropic.com/",
    )

    # Anthropic Model Selection
    anthropic_model: str = Field(
        default="claude-sonnet-4-5-20250929",
        validation_alias="ANTHROPIC_MODEL",
        description="Available: claude-sonnet-4-5-20250929 (recommended), claude-opus-4-5-20251101, claude-haiku-4-5-20251001",
    )

    # ==================== Qdrant Vector Database ====================
    qdrant_host: str = Field(
        default="localhost",
        validation_alias="QDRANT_HOST",
        description="Qdrant server hostname/IP",
    )

    qdrant_port: int = Field(
        default=6333,
        validation_alias="QDRANT_PORT",
        description="Qdrant server port",
    )

    # Qdrant Collections for document embeddings
    documents_collection: str = "legal_documents"
    document_chunks_collection: str = "document_chunks"

    # ==================== Authorization Settings ====================
    permission_cache_ttl: int = Field(
        default=300,
        validation_alias="PERMISSION_CACHE_TTL",
        description="Permission cache TTL in seconds",
    )

    admin_email: str = Field(
        default="admin@legalmind.local",
        validation_alias="ADMIN_EMAIL",
        description="Default admin email for seeding",
    )

    admin_default_password: str = Field(
        default="",
        validation_alias="ADMIN_PASSWORD",
        description="Default admin password (leave empty for auto-generation)",
    )

    # ==================== S3 / Object Storage ====================
    s3_bucket: Optional[str] = Field(
        default=None,
        validation_alias="S3_BUCKET",
        description="S3 bucket name for document storage",
    )

    s3_endpoint_url: Optional[str] = Field(
        default=None,
        validation_alias="S3_ENDPOINT_URL",
        description="Custom S3 endpoint URL (for minio or compatible services)",
    )

    s3_region: Optional[str] = Field(
        default=None,
        validation_alias="S3_REGION",
        description="S3 region (optional)",
    )

    # Frontend-visible permissions configuration
    # Comma-separated list of permission prefixes that are safe to expose to the frontend (e.g. "ui,feature").
    frontend_visible_permission_prefixes: str = Field(
        default="",
        validation_alias="FRONTEND_VISIBLE_PERMISSION_PREFIXES",
        description="Comma-separated prefixes of permissions that can be safely shown to frontend",
    )

    @property
    def frontend_visible_permission_prefixes_list(self) -> list[str]:
        if not self.frontend_visible_permission_prefixes:
            return []
        return [
            p.strip() for p in self.frontend_visible_permission_prefixes.split(",") if p.strip()
        ]

    # Whether clients are allowed to request the full permission list for the current user.
    # This should be disabled in production unless strictly required and protected.
    allow_client_full_permission_read: bool = Field(
        default=False,
        validation_alias="ALLOW_CLIENT_FULL_PERMISSION_READ",
        description="Allow clients to request the full computed permission list for the current user",
    )

    # ==================== Monitoring Settings ====================
    enable_metrics: bool = Field(
        default=True,
        validation_alias="ENABLE_METRICS",
        description="Enable Prometheus metrics collection",
    )

    metrics_port: int = Field(
        default=9090, validation_alias="METRICS_PORT", description="Port for metrics endpoint"
    )

    # ==================== Audit Settings ====================
    audit_log_retention_days: int = Field(
        default=90,
        validation_alias="AUDIT_LOG_RETENTION_DAYS",
        description="Days to retain audit logs",
    )

    audit_log_to_file: bool = Field(
        default=True, validation_alias="AUDIT_LOG_TO_FILE", description="Log audit events to file"
    )

    audit_log_file_path: str = Field(
        default="logs/audit_{time}.log",
        validation_alias="AUDIT_LOG_FILE_PATH",
        description="Path pattern for audit log files",
    )

    # ==================== Email Settings ====================
    resend_api_key: str = Field(
        default="",
        validation_alias="RESEND_API_KEY",
        description="Resend API key for email sending",
    )

    email_from: str = Field(
        default="noreply@legalmind.com",
        validation_alias="EMAIL_FROM",
        description="Default sender email address",
    )

    email_from_name: str = Field(
        default="LegalMind",
        validation_alias="EMAIL_FROM_NAME",
        description="Default sender name",
    )

    frontend_url: str = Field(
        default="http://localhost:3000",
        validation_alias="FRONTEND_URL",
        description="Frontend URL for email links",
    )

    email_token_expire_hours: int = Field(
        default=24,
        validation_alias="EMAIL_TOKEN_EXPIRE_HOURS",
        description="Email action token expiration in hours",
    )

    # ==================== Validation ====================
    @field_validator("mistral_api_key")
    @classmethod
    def validate_mistral_api_key(cls, v: str) -> str:
        """Ensure Mistral API key is provided."""
        if not v or not v.strip():
            raise ValueError(
                "❌ MISTRAL_API_KEY is required but not set.\n"
                "   Please add MISTRAL_API_KEY=your_key_here to your .env file.\n"
                "   Get your key from: https://console.mistral.ai/\n"
                "   This key is used for text embeddings generation."
            )
        return v.strip()

    @field_validator("anthropic_api_key")
    @classmethod
    def validate_anthropic_api_key(cls, v: str) -> str:
        """Ensure Anthropic API key is provided."""
        if not v or not v.strip():
            raise ValueError(
                "❌ ANTHROPIC_API_KEY is required but not set.\n"
                "   Please add ANTHROPIC_API_KEY=your_key_here to your .env file.\n"
                "   Get your key from: https://console.anthropic.com/\n"
                "   This key is used for LLM interactions with Claude."
            )
        return v.strip()

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        """Ensure database URL is provided."""
        if not v or not v.strip():
            raise ValueError(
                "❌ DATABASE_URL is required but not set.\n"
                "   Please add DATABASE_URL=postgresql://user:password@host:port/db to your .env file."
            )
        return v.strip()


# Global settings instance - validates on load
try:
    settings = Settings()
except ValueError as e:
    print(f"\n{'=' * 70}")
    print("⚠️  CONFIGURATION ERROR")
    print("=" * 70)
    print(f"\n{str(e)}\n")
    print("=" * 70)
    print("\nTo fix this issue:")
    print("1. Copy .env.example to .env if you haven't already:")
    print("   cp .env.example .env")
    print("\n2. Edit .env and fill in your API keys:")
    print("   - MISTRAL_API_KEY from https://console.mistral.ai/")
    print("   - ANTHROPIC_API_KEY from https://console.anthropic.com/")
    print("   - DATABASE_URL=postgresql://user:password@host:port/db")
    print("   - SECRET_KEY (any strong random string)")
    print("\n3. Restart the application\n")
    print("=" * 70 + "\n")
    raise
