"""Artifact and download schemas."""
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl


class ArtifactResponse(BaseModel):
    id: UUID
    project_id: UUID
    build_id: UUID
    name: str
    type: str
    file_path: str
    file_size: int
    checksum_sha256: str
    mime_type: Optional[str]
    version_name: Optional[str]
    version_code: Optional[int]
    bundle_identifier: Optional[str]
    storage_provider: str
    storage_bucket: str
    storage_key: str
    storage_region: str
    uploaded_by_id: UUID
    created_at: datetime
    # Relations
    build_number: Optional[int] = None
    uploaded_by_name: Optional[str] = None

    class Config:
        from_attributes = True


class ArtifactListResponse(BaseModel):
    artifacts: List[ArtifactResponse]
    total: int
    limit: int
    offset: int


class ArtifactUploadInitRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    type: str = Field(..., pattern="^(APK|AAB|IPA|ZIP|TAR_GZ|BUILD_REPORT|TEST_REPORT|SECURITY_REPORT|OTA_MANIFEST|OTHER)$")
    file_size: int = Field(..., gt=0)
    checksum_sha256: str = Field(..., min_length=64, max_length=64)
    mime_type: Optional[str] = None
    version_name: Optional[str] = None
    version_code: Optional[int] = None
    bundle_identifier: Optional[str] = None


class ArtifactUploadInitResponse(BaseModel):
    artifact_id: UUID
    upload_url: str
    upload_method: str = "PUT"
    expires_in: int


class ArtifactUploadCompleteRequest(BaseModel):
    artifact_id: UUID


class DownloadLinkCreate(BaseModel):
    artifact_id: UUID
    name: Optional[str] = None
    password: Optional[str] = Field(None, min_length=4, max_length=100)
    expires_in_days: Optional[int] = Field(None, ge=1, le=365)
    max_downloads: Optional[int] = Field(None, ge=1)


class DownloadLinkResponse(BaseModel):
    id: UUID
    artifact_id: UUID
    token: str
    name: Optional[str]
    expires_at: Optional[datetime]
    max_downloads: Optional[int]
    download_count: int
    is_active: bool
    download_url: HttpUrl
    qr_code_url: Optional[HttpUrl] = None
    created_at: datetime

    class Config:
        from_attributes = True


class DownloadLinkListResponse(BaseModel):
    links: List[DownloadLinkResponse]
    total: int
    limit: int
    offset: int


class DownloadAccessLogResponse(BaseModel):
    id: UUID
    download_link_id: UUID
    ip_address: Optional[str]
    user_agent: Optional[str]
    success: bool
    error_message: Optional[str]
    timestamp: datetime

    class Config:
        from_attributes = True


class QRCodeResponse(BaseModel):
    id: UUID
    download_link_id: UUID
    image_url: HttpUrl
    created_at: datetime

    class Config:
        from_attributes = True


class BrandedDownloadPageCreate(BaseModel):
    title: str = Field(default="BuildForge Downloads", max_length=200)
    description: Optional[str] = None
    logo_url: Optional[HttpUrl] = None
    background_color: str = Field(default="#1a1a2e", pattern="^#[0-9a-fA-F]{6}$")
    primary_color: str = Field(default="#00d4aa", pattern="^#[0-9a-fA-F]{6}$")
    custom_css: Optional[str] = None
    show_qr_codes: bool = True
    show_checksums: bool = True
    password_protected: bool = False
    page_password: Optional[str] = Field(None, min_length=4, max_length=100)


class BrandedDownloadPageResponse(BaseModel):
    id: UUID
    project_id: UUID
    title: str
    description: Optional[str]
    logo_url: Optional[str]
    background_color: str
    primary_color: str
    custom_css: Optional[str]
    show_qr_codes: bool
    show_checksums: bool
    password_protected: bool
    is_active: bool
    page_url: HttpUrl
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True