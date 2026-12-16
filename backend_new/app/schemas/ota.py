"""OTA (Over-The-Air) update schemas."""
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl


class OTAUpdateCreate(BaseModel):
    version: str = Field(..., min_length=1, max_length=50)
    build_number: int
    platform: str = Field(..., pattern="^(android|ios|both)$")
    title: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None
    changelog: Optional[str] = None
    release_id: Optional[UUID] = None
    artifact_id: Optional[UUID] = None
    download_url: Optional[HttpUrl] = None
    checksum_sha256: Optional[str] = None
    file_size: Optional[int] = None
    min_app_version: Optional[str] = None
    max_app_version: Optional[str] = None
    is_mandatory: bool = False
    rollout_percentage: int = Field(default=100, ge=1, le=100)


class OTAUpdateUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    changelog: Optional[str] = None
    status: Optional[str] = Field(None, pattern="^(draft|published|archived)$")
    rollout_percentage: Optional[int] = Field(None, ge=1, le=100)


class OTAUpdateResponse(BaseModel):
    id: UUID
    project_id: UUID
    release_id: Optional[UUID]
    version: str
    build_number: int
    platform: str
    title: Optional[str]
    description: Optional[str]
    changelog: Optional[str]
    artifact_id: Optional[UUID]
    download_url: Optional[str]
    checksum_sha256: Optional[str]
    file_size: Optional[int]
    min_app_version: Optional[str]
    max_app_version: Optional[str]
    is_mandatory: bool
    rollout_percentage: int
    status: str
    published_at: Optional[datetime]
    created_by_id: UUID
    created_at: datetime
    updated_at: datetime
    # Relations
    project_name: Optional[str] = None
    rollouts: List[dict] = []

    class Config:
        from_attributes = True


class OTAUpdateListResponse(BaseModel):
    updates: List[OTAUpdateResponse]
    total: int
    limit: int
    offset: int


class OTARolloutCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    target_percentage: int = Field(default=100, ge=1, le=100)
    target_groups: Optional[List[str]] = None
    target_versions: Optional[List[str]] = None
    excluded_versions: Optional[List[str]] = None
    start_at: Optional[datetime] = None
    end_at: Optional[datetime] = None


class OTARolloutUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = Field(None, pattern="^(DRAFT|PENDING|IN_PROGRESS|PAUSED|COMPLETED|ROLLED_BACK|FAILED)$")
    target_percentage: Optional[int] = Field(None, ge=1, le=100)
    target_groups: Optional[List[str]] = None
    start_at: Optional[datetime] = None
    end_at: Optional[datetime] = None


class OTARolloutAction(BaseModel):
    action: str = Field(..., pattern="^(start|pause|resume|rollback|complete)$")
    reason: Optional[str] = None


class OTARolloutResponse(BaseModel):
    id: UUID
    ota_update_id: UUID
    name: str
    description: Optional[str]
    status: str
    target_percentage: int
    target_groups: Optional[str]
    target_versions: Optional[str]
    excluded_versions: Optional[str]
    start_at: Optional[datetime]
    end_at: Optional[datetime]
    devices_reached: int
    devices_updated: int
    devices_failed: int
    rolled_back_at: Optional[datetime]
    rollback_reason: Optional[str]
    previous_rollout_id: Optional[UUID]
    created_by_id: UUID
    created_at: datetime
    updated_at: datetime
    # Relations
    ota_update_version: Optional[str] = None

    class Config:
        from_attributes = True


class OTADeviceStatusResponse(BaseModel):
    id: UUID
    rollout_id: UUID
    device_id: str
    device_model: Optional[str]
    os_version: Optional[str]
    app_version: Optional[str]
    status: str
    error_message: Optional[str]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class OTAManifestResponse(BaseModel):
    """Response format for OTA client."""
    version: str
    build_number: int
    title: Optional[str]
    description: Optional[str]
    changelog: Optional[str]
    download_url: str
    checksum_sha256: str
    file_size: int
    is_mandatory: bool
    min_app_version: Optional[str]
    max_app_version: Optional[str]
    platform: str
    published_at: datetime


class OTACheckRequest(BaseModel):
    """Request to check for OTA updates."""
    app_version: str
    platform: str
    build_number: int
    device_id: Optional[str] = None


class OTACheckResponse(BaseModel):
    """Response for OTA update check."""
    has_update: bool
    update: Optional[OTAManifestResponse] = None
    message: Optional[str] = None


class OTAInstallRequest(BaseModel):
    """Request to report OTA installation status."""
    device_id: str
    status: str  # downloading, installing, completed, failed
    error_message: Optional[str] = None


class OTAInstallResponse(BaseModel):
    """Response for OTA installation report."""
    success: bool
    message: str