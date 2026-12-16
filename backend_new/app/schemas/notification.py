"""Notification schemas."""
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class NotificationPreferenceCreate(BaseModel):
    event: str = Field(..., pattern="^(build_started|build_success|build_failed|build_cancelled|release_created|release_published|release_approval_required|artifact_ready|worker_offline|worker_online|security_scan_failed|ota_rollout_started|ota_rollout_completed|ota_rollout_failed)$")
    channel: str = Field(..., pattern="^(email|slack|teams|webhook|in_app)$")
    enabled: bool = True
    project_id: Optional[UUID] = None


class NotificationPreferenceUpdate(BaseModel):
    enabled: Optional[bool] = None


class NotificationPreferenceResponse(BaseModel):
    id: UUID
    user_id: UUID
    project_id: Optional[UUID]
    event: str
    channel: str
    enabled: bool
    created_at: datetime
    updated_at: datetime
    project_name: Optional[str] = None

    class Config:
        from_attributes = True


class NotificationCreate(BaseModel):
    user_id: UUID
    project_id: Optional[UUID] = None
    event: str
    channel: str
    title: str
    message: str
    metadata: Optional[dict] = None


class NotificationUpdate(BaseModel):
    read: Optional[bool] = None
    read_at: Optional[datetime] = None


class NotificationPreferencesUpdate(BaseModel):
    preferences: List[NotificationPreferenceCreate]


class NotificationPreferencesResponse(BaseModel):
    preferences: List[NotificationPreferenceResponse]


class NotificationChannelConfig(BaseModel):
    channel: str
    enabled: bool
    config: Optional[dict] = None


class NotificationResponse(BaseModel):
    id: UUID
    user_id: UUID
    project_id: Optional[UUID]
    event: str
    channel: str
    title: str
    message: str
    metadata: Optional[dict]
    read: bool
    read_at: Optional[datetime]
    sent_at: Optional[datetime]
    delivery_status: str
    delivery_error: Optional[str]
    created_at: datetime
    project_name: Optional[str] = None

    class Config:
        from_attributes = True


class NotificationListResponse(BaseModel):
    notifications: List[NotificationResponse]
    total: int
    limit: int
    offset: int
    unread_count: int


class NotificationMarkReadRequest(BaseModel):
    notification_ids: List[UUID]


class TestNotificationRequest(BaseModel):
    channel: str = Field(..., pattern="^(email|slack|teams|webhook|in_app)$")
    title: str
    message: str
    project_id: Optional[UUID] = None