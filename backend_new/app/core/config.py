"""Application configuration using Pydantic Settings."""
from functools import lru_cache
from typing import List, Optional
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    APP_NAME: str = "BuildForge"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    API_PREFIX: str = "/api/v1"
    SECRET_KEY: str = Field(..., description="Secret key for JWT signing")

    # CORS - stored as comma-separated string, parsed to list
    CORS_ORIGINS_STR: str = Field(
        default="http://localhost:5173",
        alias="CORS_ORIGINS",
        description="Comma-separated list of allowed CORS origins"
    )

    @property
    def CORS_ORIGINS(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS_STR.split(",")]

    # Database
    DATABASE_URL: str = Field(
        default="postgresql+asyncpg://buildforge:buildforge@localhost:5432/buildforge",
        description="PostgreSQL async connection string"
    )
    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20

    # Redis
    REDIS_URL: str = Field(
        default="redis://localhost:6379/0",
        description="Redis connection string"
    )
    REDIS_MAX_CONNECTIONS: int = 50

    # Celery
    CELERY_BROKER_URL: str = Field(
        default="redis://localhost:6379/1",
        description="Celery broker URL"
    )
    CELERY_RESULT_BACKEND: str = Field(
        default="redis://localhost:6379/2",
        description="Celery result backend URL"
    )
    CELERY_TASK_TRACK_STARTED: bool = True
    CELERY_TASK_TIME_LIMIT: int = 3600  # 1 hour
    CELERY_WORKER_PREFETCH_MULTIPLIER: int = 1

    # JWT
    JWT_ALGORITHM: str = "RS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    JWT_PRIVATE_KEY: str = Field(..., description="RSA private key for JWT signing")
    JWT_PUBLIC_KEY: str = Field(..., description="RSA public key for JWT verification")

    # Entra ID / Azure AD
    ENTRA_TENANT_ID: str = Field(..., description="Azure AD tenant ID")
    ENTRA_CLIENT_ID: str = Field(..., description="Azure AD app client ID")
    ENTRA_CLIENT_SECRET: str = Field(..., description="Azure AD app client secret")
    ENTRA_AUTHORITY: str = Field(
        default="",
        description="Entra authority URL (auto-generated if empty)"
    )
    ENTRA_SCOPE: str = Field(
        default="api://{client_id}/.default",
        description="Entra API scope"
    )

    @property
    def entra_authority_url(self) -> str:
        if self.ENTRA_AUTHORITY:
            return self.ENTRA_AUTHORITY
        return f"https://login.microsoftonline.com/{self.ENTRA_TENANT_ID}"

    @property
    def entra_scope_url(self) -> str:
        return self.ENTRA_SCOPE.format(client_id=self.ENTRA_CLIENT_ID)

    # S3/MinIO
    S3_ENDPOINT_URL: str = Field(
        default="http://localhost:9000",
        description="S3/MinIO endpoint URL"
    )
    S3_ACCESS_KEY: str = Field(..., description="S3 access key")
    S3_SECRET_KEY: str = Field(..., description="S3 secret key")
    S3_BUCKET: str = Field(default="buildforge-artifacts", description="S3 bucket name")
    S3_REGION: str = Field(default="us-east-1", description="S3 region")
    S3_PUBLIC_URL: Optional[str] = Field(
        default=None,
        description="Public URL for signed URLs (e.g., CDN URL)"
    )

    # OpenBao / Vault
    OPENBAO_URL: Optional[str] = Field(default=None, description="OpenBao/Vault URL")
    OPENBAO_TOKEN: Optional[str] = Field(default=None, description="OpenBao token")
    OPENBAO_NAMESPACE: Optional[str] = Field(default=None, description="OpenBao namespace")
    OPENBAO_MOUNT_PATH: str = Field(default="secret", description="OpenBao secrets mount path")

    # Expo EAS
    EXPO_EAS_ENABLED: bool = False
    EXPO_EAS_TOKEN: Optional[str] = Field(default=None, description="Expo EAS access token")
    EXPO_EAS_ACCOUNT: Optional[str] = Field(default=None, description="Expo account name")

    # OTA
    OTA_ENABLED: bool = False
    OTA_BASE_URL: Optional[str] = Field(default=None, description="Base URL for OTA manifests")

    # Monitoring
    PROMETHEUS_ENABLED: bool = True
    GRAFANA_URL: Optional[str] = Field(default=None, description="Grafana URL for dashboard links")

    # Notifications
    SLACK_WEBHOOK_URL: Optional[str] = Field(default=None)
    TEAMS_WEBHOOK_URL: Optional[str] = Field(default=None)
    SMTP_HOST: Optional[str] = Field(default=None)
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = Field(default=None)
    SMTP_PASSWORD: Optional[str] = Field(default=None)
    SMTP_FROM: Optional[str] = Field(default=None)

    # File Upload
    MAX_UPLOAD_SIZE: int = 500 * 1024 * 1024  # 500MB
    ALLOWED_ARTIFACT_TYPES_STR: str = Field(
        default="apk,aab,ipa,zip,tar.gz,json,txt",
        alias="ALLOWED_ARTIFACT_TYPES",
        description="Comma-separated list of allowed artifact types"
    )

    @property
    def ALLOWED_ARTIFACT_TYPES(self) -> List[str]:
        return [t.strip() for t in self.ALLOWED_ARTIFACT_TYPES_STR.split(",")]

    # Artifact Retention
    DEFAULT_ARTIFACT_RETENTION_DAYS: int = 90
    MAX_ARTIFACT_RETENTION_DAYS: int = 365

    # Build
    DEFAULT_BUILD_TIMEOUT: int = 3600  # 1 hour
    MAX_CONCURRENT_BUILDS_PER_WORKER: int = 2

    # WebSocket
    WS_HEARTBEAT_INTERVAL: int = 30  # seconds
    WS_MAX_MESSAGE_SIZE: int = 16 * 1024 * 1024  # 16MB


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()