"""Project schemas."""
from datetime import datetime
from typing import Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl


class RepositoryConfig(BaseModel):
    url: Optional[HttpUrl] = None
    provider: Optional[str] = None  # github, gitlab, azure_devops, bitbucket, generic
    branch: str = "main"
    auth_type: Optional[str] = None  # https_token, ssh_key, oauth, none
    credentials_ref: Optional[str] = None  # OpenBao reference


class BuildConfig(BaseModel):
    build_command: Optional[str] = None
    env_vars: Optional[Dict[str, str]] = None
    framework: Optional[str] = None
    android_keystore_ref: Optional[str] = None
    ios_cert_ref: Optional[str] = None


class NotificationConfig(BaseModel):
    notify_on_build_failure: bool = True
    notify_on_build_success: bool = False
    slack_webhook_url: Optional[HttpUrl] = None
    teams_webhook_url: Optional[HttpUrl] = None


class ProjectBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=100, pattern="^[a-z0-9-]+$")
    description: Optional[str] = None


class ProjectCreate(ProjectBase):
    repository: Optional[RepositoryConfig] = None
    build_config: Optional[BuildConfig] = None
    notification_config: Optional[NotificationConfig] = None
    artifact_retention_days: int = Field(default=90, ge=1, le=365)
    max_artifacts_per_build: int = Field(default=10, ge=1, le=100)


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    is_active: Optional[bool] = None
    repository: Optional[RepositoryConfig] = None
    build_config: Optional[BuildConfig] = None
    notification_config: Optional[NotificationConfig] = None
    artifact_retention_days: Optional[int] = Field(None, ge=1, le=365)
    max_artifacts_per_build: Optional[int] = Field(None, ge=1, le=100)


class ProjectResponse(ProjectBase):
    id: UUID
    is_active: bool
    repository_url: Optional[str]
    repository_provider: Optional[str]
    repository_branch: str
    repository_auth_type: Optional[str]
    repository_credentials_ref: Optional[str]
    build_command: Optional[str]
    build_env_vars: Optional[str]
    framework: Optional[str]
    android_keystore_ref: Optional[str]
    ios_cert_ref: Optional[str]
    notify_on_build_failure: bool
    notify_on_build_success: bool
    slack_webhook_url: Optional[str]
    teams_webhook_url: Optional[str]
    artifact_retention_days: int
    max_artifacts_per_build: int
    created_at: datetime
    updated_at: datetime
    user_role: Optional[str] = None
    member_count: int = 0
    build_count: int = 0
    last_build_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ProjectListResponse(BaseModel):
    projects: List[ProjectResponse]
    total: int
    limit: int
    offset: int


# Project Members
class ProjectMemberCreate(BaseModel):
    user_id: UUID
    role: str = Field(default="DEVELOPER", pattern="^(OWNER|ADMIN|DEVELOPER|VIEWER)$")


class ProjectMemberUpdate(BaseModel):
    role: str = Field(..., pattern="^(OWNER|ADMIN|DEVELOPER|VIEWER)$")


class ProjectMemberResponse(BaseModel):
    id: UUID
    user_id: UUID
    project_id: UUID
    role: str
    joined_at: datetime
    user_email: Optional[str] = None
    user_name: Optional[str] = None
    user_avatar_url: Optional[str] = None
    user_global_role: Optional[str] = None

    class Config:
        from_attributes = True


# Project Templates
class ProjectTemplateCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    framework: str
    build_command: str
    build_env_vars: Optional[str] = None
    is_public: bool = False


class ProjectTemplateResponse(BaseModel):
    id: UUID
    name: str
    description: Optional[str]
    framework: str
    build_command: str
    build_env_vars: Optional[str]
    is_public: bool
    created_by_id: Optional[UUID]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Build Templates
class BuildTemplateCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    environment: str = "development"
    build_command: Optional[str] = None
    build_env_vars: Optional[str] = None
    artifact_patterns: Optional[List[str]] = None
    is_default: bool = False


class BuildTemplateUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    environment: Optional[str] = None
    build_command: Optional[str] = None
    build_env_vars: Optional[str] = None
    artifact_patterns: Optional[List[str]] = None
    is_default: Optional[bool] = None


class BuildTemplateResponse(BaseModel):
    id: UUID
    project_id: UUID
    name: str
    description: Optional[str]
    environment: str
    build_command: Optional[str]
    build_env_vars: Optional[str]
    artifact_patterns: Optional[str]
    is_default: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True