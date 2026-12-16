"""Webhook schemas."""
from datetime import datetime
from typing import List, Optional, Dict
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl


class WebhookCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    url: HttpUrl
    secret: Optional[str] = Field(None, max_length=500)
    events: List[str] = Field(..., min_length=1)
    is_active: bool = True
    headers: Optional[Dict[str, str]] = None
    timeout_seconds: int = Field(default=30, ge=5, le=300)
    max_retries: int = Field(default=3, ge=0, le=10)


class WebhookUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    url: Optional[HttpUrl] = None
    secret: Optional[str] = Field(None, max_length=500)
    events: Optional[List[str]] = None
    is_active: Optional[bool] = None
    headers: Optional[Dict[str, str]] = None
    timeout_seconds: Optional[int] = Field(None, ge=5, le=300)
    max_retries: Optional[int] = Field(None, ge=0, le=10)


class WebhookResponse(BaseModel):
    id: UUID
    project_id: UUID
    name: str
    url: str
    events: List[str]
    is_active: bool
    headers: Optional[Dict[str, str]]
    timeout_seconds: int
    max_retries: int
    last_triggered_at: Optional[datetime]
    last_success_at: Optional[datetime]
    failure_count: int
    created_by_id: UUID
    created_at: datetime
    updated_at: datetime
    project_name: Optional[str] = None

    class Config:
        from_attributes = True


class WebhookListResponse(BaseModel):
    webhooks: List[WebhookResponse]
    total: int
    limit: int
    offset: int


class WebhookDeliveryResponse(BaseModel):
    id: UUID
    webhook_id: UUID
    event: str
    payload: dict
    attempt: int
    success: bool
    response_status: Optional[int]
    response_body: Optional[str]
    error: Optional[str]
    duration_ms: int
    created_at: datetime
    completed_at: Optional[datetime]

    class Config:
        from_attributes = True


class WebhookDeliveryListResponse(BaseModel):
    deliveries: List[WebhookDeliveryResponse]
    total: int
    limit: int
    offset: int


class WebhookTestRequest(BaseModel):
    test_data: Optional[dict] = None


class WebhookTestResponse(BaseModel):
    task_id: str
    status: str
    message: str