"""Dashboard API routes."""
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func, and_, case
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.api.deps import (
    require_auth,
    get_project_or_404,
    require_project_admin,
    require_project_viewer,
)
from app.models import (
    Project,
    Build,
    BuildStatus,
    Artifact,
    Release,
    ReleaseStatus,
    QualityGateResult,
    ProjectMember,
    User,
    AuditLog,
    Worker,
)
from app.schemas import (
    DashboardStatsResponse,
    BuildTrendsResponse,
    WorkerUtilizationResponse,
    ProjectActivityResponse,
    RecentActivityResponse,
)

router = APIRouter()


@router.get("/stats", response_model=DashboardStatsResponse)
async def get_dashboard_stats(
    project_id: Optional[UUID] = Query(None),
    days: int = Query(30, ge=1, le=365),
    member: ProjectMember = Depends(require_project_viewer),
    db: AsyncSession = Depends(get_db),
):
    """Get dashboard statistics."""
    project = await get_project_or_404(member.project_id, db)
    since = datetime.now(timezone.utc) - timedelta(days=days)

    # Build stats
    build_stats = await db.execute(
        select(
            func.count(Build.id).label("total"),
            func.sum(case((Build.status == BuildStatus.COMPLETED, 1), else_=0)).label("success"),
            func.sum(case((Build.status == BuildStatus.FAILED, 1), else_=0)).label("failed"),
            func.sum(case((Build.status == BuildStatus.RUNNING, 1), else_=0)).label("running"),
            func.sum(case((Build.status == BuildStatus.QUEUED, 1), else_=0)).label("queued"),
            func.sum(case((Build.status == BuildStatus.CANCELLED, 1), else_=0)).label("cancelled"),
            func.avg(
                case(
                    (and_(Build.started_at.isnot(None), Build.completed_at.isnot(None)),
                     func.extract('epoch', Build.completed_at - Build.started_at)),
                    else_=None
                )
            ).label("avg_duration"),
        )
        .where(Build.project_id == project.id, Build.created_at >= since)
    )
    bs = build_stats.one()

    # Artifact stats
    artifact_stats = await db.execute(
        select(
            func.count(Artifact.id).label("total"),
            func.sum(Artifact.file_size).label("total_size"),
            func.count(Artifact.id.distinct()).label("unique_builds"),
        )
        .where(Artifact.project_id == project.id, Artifact.created_at >= since)
    )
    as_ = artifact_stats.one()

    # Release stats
    release_stats = await db.execute(
        select(
            func.count(Release.id).label("total"),
            func.sum(case((Release.status == ReleaseStatus.PUBLISHED, 1), else_=0)).label("published"),
            func.sum(case((Release.status == ReleaseStatus.DRAFT, 1), else_=0)).label("draft"),
        )
        .where(Release.project_id == project.id, Release.created_at >= since)
    )
    rs = release_stats.one()

    # Active workers
    active_workers = await db.execute(
        select(func.count(Worker.id))
        .where(Worker.project_id == project.id, Worker.status == "active")
    )

    # Pending approvals
    pending_approvals = await db.execute(
        select(func.count(Release.id))
        .where(
            Release.project_id == project.id,
            Release.status == ReleaseStatus.PENDING_APPROVAL,
        )
    )

    return DashboardStatsResponse(
        project_id=str(project.id),
        project_name=project.name,
        builds={
            "total": bs.total or 0,
            "success": bs.success or 0,
            "failed": bs.failed or 0,
            "running": bs.running or 0,
            "queued": bs.queued or 0,
            "cancelled": bs.cancelled or 0,
            "success_rate": round((bs.success or 0) / max(bs.total or 1, 1) * 100, 1),
            "avg_duration_seconds": round(bs.avg_duration or 0, 1),
        },
        artifacts={
            "total": as_.total or 0,
            "total_size_bytes": as_.total_size or 0,
            "unique_builds": as_.unique_builds or 0,
        },
        releases={
            "total": rs.total or 0,
            "published": rs.published or 0,
            "draft": rs.draft or 0,
        },
        workers={"active": active_workers.scalar() or 0},
        pending_approvals=pending_approvals.scalar() or 0,
        period_days=days,
    )


@router.get("/build-trends", response_model=BuildTrendsResponse)
async def get_build_trends(
    project_id: Optional[UUID] = Query(None),
    days: int = Query(30, ge=1, le=365),
    interval: str = Query("day", pattern="^(day|week|month)$"),
    member: ProjectMember = Depends(require_project_viewer),
    db: AsyncSession = Depends(get_db),
):
    """Get build trends over time."""
    project = await get_project_or_404(member.project_id, db)
    since = datetime.now(timezone.utc) - timedelta(days=days)

    # Determine date trunc function
    if interval == "day":
        date_trunc = func.date_trunc('day', Build.created_at)
    elif interval == "week":
        date_trunc = func.date_trunc('week', Build.created_at)
    else:
        date_trunc = func.date_trunc('month', Build.created_at)

    # Get trends
    result = await db.execute(
        select(
            date_trunc.label("period"),
            func.count(Build.id).label("total"),
            func.sum(case((Build.status == BuildStatus.COMPLETED, 1), else_=0)).label("success"),
            func.sum(case((Build.status == BuildStatus.FAILED, 1), else_=0)).label("failed"),
            func.avg(
                case(
                    (and_(Build.started_at.isnot(None), Build.completed_at.isnot(None)),
                     func.extract('epoch', Build.completed_at - Build.started_at)),
                    else_=None
                )
            ).label("avg_duration"),
        )
        .where(Build.project_id == project.id, Build.created_at >= since)
        .group_by(date_trunc)
        .order_by(date_trunc)
    )

    trends = []
    for row in result:
        trends.append({
            "period": row.period.isoformat() if row.period else None,
            "total": row.total or 0,
            "success": row.success or 0,
            "failed": row.failed or 0,
            "success_rate": round((row.success or 0) / max(row.total or 1, 1) * 100, 1),
            "avg_duration_seconds": round(row.avg_duration or 0, 1),
        })

    return BuildTrendsResponse(
        project_id=str(project.id),
        interval=interval,
        days=days,
        trends=trends,
    )


@router.get("/worker-utilization", response_model=WorkerUtilizationResponse)
async def get_worker_utilization(
    project_id: Optional[UUID] = Query(None),
    days: int = Query(7, ge=1, le=30),
    member: ProjectMember = Depends(require_project_viewer),
    db: AsyncSession = Depends(get_db),
):
    """Get worker utilization stats."""
    project = await get_project_or_404(member.project_id, db)

    # Get all workers for project
    workers_result = await db.execute(
        select(Worker).where(Worker.project_id == project.id)
    )
    workers = workers_result.scalars().all()

    worker_stats = []
    for worker in workers:
        # Builds handled by this worker
        builds_result = await db.execute(
            select(
                func.count(Build.id).label("total"),
                func.sum(case((Build.status == BuildStatus.COMPLETED, 1), else_=0)).label("success"),
                func.sum(case((Build.status == BuildStatus.FAILED, 1), else_=0)).label("failed"),
                func.avg(
                    case(
                        (and_(Build.started_at.isnot(None), Build.completed_at.isnot(None)),
                         func.extract('epoch', Build.completed_at - Build.started_at)),
                        else_=None
                    )
                ).label("avg_duration"),
            )
            .where(Build.worker_id == worker.id, Build.created_at >= datetime.now(timezone.utc) - timedelta(days=days))
        )
        bs = builds_result.one()

        worker_stats.append({
            "worker_id": str(worker.id),
            "worker_name": worker.name,
            "platform": worker.platform.value,
            "status": worker.status,
            "current_load": worker.current_load,
            "max_load": worker.max_load,
            "utilization_percent": round(worker.current_load / max(worker.max_load, 1) * 100, 1),
            "builds_last_7d": bs.total or 0,
            "success_last_7d": bs.success or 0,
            "failed_last_7d": bs.failed or 0,
            "avg_duration_seconds": round(bs.avg_duration or 0, 1),
            "last_heartbeat": worker.last_heartbeat.isoformat() if worker.last_heartbeat else None,
        })

    # Summary
    total_workers = len(workers)
    active_workers = sum(1 for w in workers if w.status == "active")
    total_load = sum(w.current_load for w in workers)
    total_capacity = sum(w.max_load for w in workers)

    return WorkerUtilizationResponse(
        project_id=str(project.id),
        days=days,
        summary={
            "total_workers": total_workers,
            "active_workers": active_workers,
            "idle_workers": total_workers - active_workers,
            "total_load": total_load,
            "total_capacity": total_capacity,
            "overall_utilization": round(total_load / max(total_capacity, 1) * 100, 1),
        },
        workers=worker_stats,
    )


@router.get("/project-activity", response_model=ProjectActivityResponse)
async def get_project_activity(
    days: int = Query(30, ge=1, le=365),
    limit: int = Query(10, ge=1, le=50),
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get activity across user's projects."""
    if current_user.global_role.value == "ADMIN":
        projects_result = await db.execute(select(Project))
    else:
        projects_result = await db.execute(
            select(Project)
            .join(ProjectMember, Project.id == ProjectMember.project_id)
            .where(ProjectMember.user_id == current_user.id)
        )
    projects = projects_result.scalars().all()

    project_activities = []
    for project in projects:
        since = datetime.now(timezone.utc) - timedelta(days=days)

        # Build count
        build_count = await db.execute(
            select(func.count(Build.id))
            .where(Build.project_id == project.id, Build.created_at >= since)
        )

        # Release count
        release_count = await db.execute(
            select(func.count(Release.id))
            .where(Release.project_id == project.id, Release.created_at >= since)
        )

        # Artifact count
        artifact_count = await db.execute(
            select(func.count(Artifact.id))
            .where(Artifact.project_id == project.id, Artifact.created_at >= since)
        )

        # Last build
        last_build = await db.execute(
            select(Build)
            .where(Build.project_id == project.id)
            .order_by(desc(Build.created_at))
            .limit(1)
        )

        project_activities.append({
            "project_id": str(project.id),
            "project_name": project.name,
            "project_slug": project.slug,
            "build_count": build_count.scalar() or 0,
            "release_count": release_count.scalar() or 0,
            "artifact_count": artifact_count.scalar() or 0,
            "last_build_at": last_build.scalar().created_at.isoformat() if last_build.scalar() else None,
        })

    # Sort by last activity
    project_activities.sort(key=lambda x: x["last_build_at"] or "", reverse=True)

    return ProjectActivityResponse(
        projects=project_activities[:limit],
    )


@router.get("/recent-activity", response_model=RecentActivityResponse)
async def get_recent_activity(
    project_id: Optional[UUID] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    member: Optional[ProjectMember] = Depends(require_project_viewer),
    db: AsyncSession = Depends(get_db),
):
    """Get recent activity feed."""
    since = datetime.now(timezone.utc) - timedelta(days=7)

    # Build recent activity from audit logs
    if member:
        project = await get_project_or_404(member.project_id, db)
        query = select(AuditLog).where(
            AuditLog.project_id == project.id,
            AuditLog.created_at >= since,
        )
    elif current_user.global_role.value == "ADMIN":
        query = select(AuditLog).where(AuditLog.created_at >= since)
    else:
        # Get user's projects
        user_projects = await db.execute(
            select(ProjectMember.project_id).where(ProjectMember.user_id == current_user.id)
        )
        project_ids = [str(p) for p in user_projects.scalars().all()]
        query = select(AuditLog).where(
            AuditLog.project_id.in_(project_ids),
            AuditLog.created_at >= since,
        )

    query = query.order_by(desc(AuditLog.created_at)).limit(limit)
    result = await db.execute(query)
    logs = result.scalars().all()

    activities = []
    for log in logs:
        user = await db.get(User, log.user_id) if log.user_id else None
        activities.append({
            "id": str(log.id),
            "action": log.action,
            "resource_type": log.resource_type,
            "resource_id": str(log.resource_id) if log.resource_id else None,
            "user_id": str(log.user_id) if log.user_id else None,
            "user_name": user.name if user else "System",
            "user_email": user.email if user else None,
            "details": log.details,
            "ip_address": log.ip_address,
            "created_at": log.created_at.isoformat(),
        })

    return RecentActivityResponse(
        activities=activities,
        total=len(activities),
    )


@router.get("/global-stats")
async def get_global_stats(
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get global platform stats (admin only)."""
    if current_user.global_role.value != "ADMIN":
        raise HTTPException(status_code=403, detail="Admin access required")

    # Projects
    projects_total = await db.execute(select(func.count(Project.id)))
    projects_active = await db.execute(
        select(func.count(Project.id)).where(Project.is_active == True)
    )

    # Users
    users_total = await db.execute(select(func.count(User.id)))
    users_active = await db.execute(
        select(func.count(User.id)).where(User.is_active == True)
    )

    # Builds (last 24h)
    since_24h = datetime.now(timezone.utc) - timedelta(hours=24)
    builds_24h = await db.execute(
        select(
            func.count(Build.id).label("total"),
            func.sum(case((Build.status == BuildStatus.COMPLETED, 1), else_=0)).label("success"),
            func.sum(case((Build.status == BuildStatus.FAILED, 1), else_=0)).label("failed"),
        )
        .where(Build.created_at >= since_24h)
    )
    b24 = builds_24h.one()

    # Workers
    workers_total = await db.execute(select(func.count(Worker.id)))
    workers_active = await db.execute(
        select(func.count(Worker.id)).where(Worker.status == "active")
    )

    # Storage
    storage_result = await db.execute(select(func.sum(Artifact.file_size)))
    total_storage = storage_result.scalar() or 0

    return {
        "projects": {
            "total": projects_total.scalar() or 0,
            "active": projects_active.scalar() or 0,
        },
        "users": {
            "total": users_total.scalar() or 0,
            "active": users_active.scalar() or 0,
        },
        "builds_24h": {
            "total": b24.total or 0,
            "success": b24.success or 0,
            "failed": b24.failed or 0,
            "success_rate": round((b24.success or 0) / max(b24.total or 1, 1) * 100, 1),
        },
        "workers": {
            "total": workers_total.scalar() or 0,
            "active": workers_active.scalar() or 0,
        },
        "storage_bytes": total_storage,
    }