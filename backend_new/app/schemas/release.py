"""Release schemas."""
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class ReleaseCreate(BaseModel):
    version: str = Field(..., min_length=1, max_length=50)
    title: Optional[str] = Field(None, max_length=255)
    changelog: Optional[str] = None
    build_id: Optional[UUID] = None
    required_approvals: int = Field(default=1, ge=1, le=10)
    approvers: Optional[List[str]] = None  # User IDs or emails


class ReleaseUpdate(BaseModel):
    title: Optional[str] = Field(None, max_length=255)
    changelog: Optional[str] = None
    status: Optional[str] = Field(None, pattern="^(DRAFT|PENDING_APPROVAL|APPROVED|REJECTED|PUBLISHED|ARCHIVED|ROLLED_BACK)$")
    required_approvals: Optional[int] = Field(None, ge=1, le=10)
    approvers: Optional[List[str]] = None


class ReleaseApprovalRequest(BaseModel):
    approved: bool
    comment: Optional[str] = None


class ReleaseArtifactAdd(BaseModel):
    artifact_id: UUID
    is_primary: bool = False
    display_order: int = 0


class ReleaseResponse(BaseModel):
    id: UUID
    project_id: UUID
    version: str
    title: Optional[str]
    changelog: Optional[str]
    status: str
    build_id: Optional[UUID]
    required_approvals: int
    approvers: Optional[str]
    approved_by: Optional[str]
    rejected_by_id: Optional[UUID]
    rejection_reason: Optional[str]
    quality_gate_passed: bool
    quality_gate_results: Optional[str]
    published_at: Optional[datetime]
    rolled_back_at: Optional[datetime]
    rollback_reason: Optional[str]
    created_by_id: UUID
    created_at: datetime
    updated_at: datetime
    # Relations
    project_name: Optional[str] = None
    project_slug: Optional[str] = None
    build_number: Optional[int] = None
    created_by_name: Optional[str] = None
    artifact_count: int = 0
    approvals: List[dict] = []

    class Config:
        from_attributes = True


class ReleaseListResponse(BaseModel):
    releases: List[ReleaseResponse]
    total: int
    limit: int
    offset: int


class ReleaseArtifactResponse(BaseModel):
    id: UUID
    release_id: UUID
    artifact_id: UUID
    is_primary: bool
    display_order: int
    created_at: datetime
    artifact_name: Optional[str] = None
    artifact_type: Optional[str] = None
    artifact_file_size: Optional[int] = None
    download_url: Optional[str] = None

    class Config:
        from_attributes = True


class ReleaseApprovalResponse(BaseModel):
    id: UUID
    release_id: UUID
    user_id: UUID
    approved: bool
    comment: Optional[str]
    created_at: datetime
    user_name: Optional[str] = None
    user_email: Optional[str] = None

    class Config:
        from_attributes = True


class QualityGateResultCreate(BaseModel):
    gate_name: str
    gate_type: str = Field(..., pattern="^(test|security|performance|manual)$")
    passed: bool
    score: Optional[float] = None
    threshold: Optional[float] = None
    details: Optional[str] = None
    artifact_url: Optional[str] = None


class QualityGateResultResponse(BaseModel):
    id: UUID
    release_id: UUID
    gate_name: str
    gate_type: str
    passed: bool
    score: Optional[float]
    threshold: Optional[float]
    details: Optional[str]
    artifact_url: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True