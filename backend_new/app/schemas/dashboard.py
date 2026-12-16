"""Dashboard and analytics schemas."""
from datetime import datetime, date
from typing import List, Optional, Dict
from uuid import UUID

from pydantic import BaseModel, Field


# Dashboard Stats
class DashboardStatsResponse(BaseModel):
    total_projects: int
    active_projects: int
    total_builds: int
    total_users: int
    total_workers: int
    online_workers: int
    builds_today: int
    builds_this_week: int
    builds_this_month: int
    success_rate_24h: float
    success_rate_7d: float
    success_rate_30d: float
    avg_build_duration_24h: Optional[float]
    avg_build_duration_7d: Optional[float]
    avg_build_duration_30d: Optional[float]


# Global Stats
class GlobalStatsResponse(BaseModel):
    total_projects: int
    active_projects: int
    total_builds: int
    total_users: int
    total_workers: int
    online_workers: int
    builds_today: int
    builds_this_week: int
    builds_this_month: int
    success_rate_24h: float
    success_rate_7d: float
    success_rate_30d: float
    avg_build_duration_24h: Optional[float]
    avg_build_duration_7d: Optional[float]
    avg_build_duration_30d: Optional[float]


# Project Stats
class ProjectStatsResponse(BaseModel):
    project_id: UUID
    project_name: str
    project_slug: str
    total_builds: int
    successful_builds: int
    failed_builds: int
    pending_builds: int
    running_builds: int
    success_rate: float
    avg_build_duration: Optional[float]
    total_artifacts: int
    total_storage_bytes: int
    last_build_at: Optional[datetime]
    builds_last_7_days: int
    builds_last_30_days: int


# Worker Utilization
class WorkerUtilizationResponse(BaseModel):
    worker_id: UUID
    worker_name: str
    status: str
    current_load: int
    max_parallel: int
    utilization_percent: float
    builds_completed_today: int
    builds_completed_7d: int
    avg_build_duration: Optional[float]
    cpu_percent: Optional[float]
    memory_percent: Optional[float]
    disk_percent: Optional[float]
    last_seen_at: Optional[datetime]


class WorkerUtilizationListResponse(BaseModel):
    workers: List[WorkerUtilizationResponse]
    total_workers: int
    online_workers: int
    total_capacity: int
    current_load: int
    overall_utilization: float


# Build Trends
class BuildTrendPoint(BaseModel):
    date: date
    total: int
    successful: int
    failed: int
    cancelled: int
    avg_duration: Optional[float]


class BuildTrendsResponse(BaseModel):
    daily: List[BuildTrendPoint]
    weekly: List[BuildTrendPoint]
    monthly: List[BuildTrendPoint]


# Build Queue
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


# Recent Activity
class ActivityItem(BaseModel):
    id: UUID
    type: str  # build_started, build_completed, build_failed, release_created, etc.
    title: str
    description: Optional[str]
    project_id: Optional[UUID]
    project_name: Optional[str]
    user_id: Optional[UUID]
    user_name: Optional[str]
    timestamp: datetime
    metadata: Optional[dict]


class RecentActivityResponse(BaseModel):
    activities: List[ActivityItem]
    total: int


# Notifications (for dashboard)
class NotificationSummary(BaseModel):
    unread_count: int
    recent: List[dict]


# Project Activity
class ProjectActivityItem(BaseModel):
    project_id: str
    project_name: str
    project_slug: str
    build_count: int
    release_count: int
    artifact_count: int
    last_build_at: Optional[str]


class ProjectActivityResponse(BaseModel):
    projects: List[ProjectActivityItem]


# Platform Settings
class PlatformSettingResponse(BaseModel):
    key: str
    value: str
    description: Optional[str]


# System Health
class SystemHealthResponse(BaseModel):
    status: str  # healthy, degraded, unhealthy
    database: str
    redis: str
    openbao: str
    s3: str
    workers_online: int
    workers_total: int
    queue_depth: int
    uptime_seconds: float