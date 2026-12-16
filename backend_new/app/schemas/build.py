"""Build schemas."""
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class BuildTriggerRequest(BaseModel):
    branch: str = Field(..., min_length=1, max_length=255)
    commit_sha: str = Field(..., min_length=1, max_length=64)
    commit_message: Optional[str] = None
    commit_author: Optional[str] = None
    pr_number: Optional[int] = None
    pr_url: Optional[str] = None
    environment: str = Field(default="development", pattern="^(development|testing|uat|production)$")
    build_template_id: Optional[UUID] = None


class BuildTriggerResponse(BaseModel):
    build_id: UUID
    build_number: int
    status: str
    message: str


class BuildLogResponse(BaseModel):
    sequence: int
    timestamp: datetime
    level: str
    message: str
    is_sensitive: bool

    class Config:
        from_attributes = True


class BuildResponse(BaseModel):
    id: UUID
    project_id: UUID
    number: int
    status: str
    trigger: str
    environment: str
    branch: str
    commit_sha: str
    commit_message: Optional[str]
    commit_author: Optional[str]
    pr_number: Optional[int]
    pr_url: Optional[str]
    triggered_by_id: UUID
    build_template_id: Optional[UUID]
    queued_at: Optional[datetime]
    started_at: Optional[datetime]
    finished_at: Optional[datetime]
    duration_seconds: Optional[int]
    error_message: Optional[str]
    error_details: Optional[str]
    version_name: Optional[str]
    version_code: Optional[int]
    expo_build_id: Optional[str]
    expo_build_url: Optional[str]
    created_at: datetime
    updated_at: datetime
    # Relations
    project_name: Optional[str] = None
    project_slug: Optional[str] = None
    triggered_by_name: Optional[str] = None
    worker_name: Optional[str] = None
    artifact_count: int = 0

    class Config:
        from_attributes = True


class BuildListResponse(BaseModel):
    builds: List[BuildResponse]
    total: int
    limit: int
    offset: int


class QueuedBuildResponse(BaseModel):
    build_id: UUID
    project_id: UUID
    project_name: str
    project_slug: str
    build_number: int
    branch: str
    trigger: str
    environment: str
    queued_at: datetime
    position: int


class BuildQueueResponse(BaseModel):
    queued: List[QueuedBuildResponse]
    running: List[QueuedBuildResponse]
    total_queued: int
    total_running: int


class BuildCancelRequest(BaseModel):
    reason: Optional[str] = None


class BuildRetryRequest(BaseModel):
    pass  # No additional fields needed


# Worker
class WorkerRegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    capabilities: List[str] = Field(default_factory=list)
    max_parallel: int = Field(default=1, ge=1, le=10)
    system_info: Optional[dict] = None


class WorkerHeartbeatRequest(BaseModel):
    capabilities: Optional[List[str]] = None
    system_info: Optional[dict] = None


class WorkerResponse(BaseModel):
    id: UUID
    name: str
    status: str
    capabilities: List[str]
    max_parallel: int
    current_load: int
    hostname: Optional[str]
    os: Optional[str]
    architecture: Optional[str]
    cpu_cores: Optional[int]
    memory_gb: Optional[float]
    disk_gb: Optional[float]
    agent_version: Optional[str]
    supported_frameworks: Optional[str]
    last_seen_at: Optional[datetime]
    last_heartbeat_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    active_builds: List[dict] = []

    class Config:
        from_attributes = True


class WorkerListResponse(BaseModel):
    workers: List[WorkerResponse]
    total: int
    limit: int
    offset: int


class WorkerMetricResponse(BaseModel):
    timestamp: datetime
    cpu_percent: Optional[float]
    memory_percent: Optional[float]
    disk_percent: Optional[float]
    network_rx_mb: Optional[float]
    network_tx_mb: Optional[float]
    active_builds: int

    class Config:
        from_attributes = True


class WorkerCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    capabilities: List[str] = Field(default_factory=list)
    max_parallel: int = Field(default=1, ge=1, le=10)
    project_id: Optional[UUID] = None


class WorkerUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    capabilities: Optional[List[str]] = None
    max_parallel: Optional[int] = Field(None, ge=1, le=10)
    status: Optional[str] = None


class WorkerHeartbeatResponse(BaseModel):
    success: bool
    worker_id: UUID
    message: str


class WorkerQueueRequest(BaseModel):
    build_id: UUID


class WorkerQueueResponse(BaseModel):
    success: bool
    build_id: UUID
    message: str


class WorkerMetricsResponse(BaseModel):
    worker_id: UUID
    metrics: List[WorkerMetricResponse]
    total: int