"""Worker API routes."""
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.api.deps import (
    require_auth,
    get_project_or_404,
    require_project_admin,
    require_project_viewer,
    require_admin,
)
from app.models import (
    Project,
    Worker,
    WorkerCapability,
    WorkerStatus,
    Build,
    BuildStatus,
    AuditLog,
)
from app.schemas import (
    WorkerCreate,
    WorkerUpdate,
    WorkerResponse,
    WorkerListResponse,
    WorkerHeartbeatRequest,
    WorkerHeartbeatResponse,
    WorkerQueueRequest,
    WorkerQueueResponse,
    WorkerMetricsResponse,
)
from app.tasks.worker_tasks import process_worker_heartbeat_task

router = APIRouter()


@router.post("", response_model=WorkerResponse, status_code=status.HTTP_201_CREATED)
async def register_worker(
    request: WorkerCreate,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Register a new worker."""
    if current_user.global_role.value != "ADMIN":
        raise HTTPException(status_code=403, detail="Admin access required")

    # Check if name already exists
    existing = await db.execute(
        select(Worker).where(Worker.name == request.name)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Worker with this name already exists")

    worker = Worker(
        name=request.name,
        platform=request.platform,
        project_id=request.project_id,
        max_load=request.max_load,
        labels=request.labels,
        status=WorkerStatus.IDLE,
        capabilities=request.capabilities,
    )
    db.add(worker)
    await db.commit()
    await db.refresh(worker)

    return WorkerResponse.model_validate(worker)


@router.get("", response_model=WorkerListResponse)
async def list_workers(
    project_id: Optional[UUID] = Query(None),
    platform: Optional[str] = Query(None),
    status: Optional[WorkerStatus] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """List workers."""
    if current_user.global_role.value != "ADMIN":
        # Non-admins can only see workers for their projects
        user_projects = await db.execute(
            select(ProjectMember.project_id).where(ProjectMember.user_id == current_user.id)
        )
        project_ids = [str(p) for p in user_projects.scalars().all()]
        if project_id and str(project_id) not in project_ids:
            raise HTTPException(status_code=403, detail="Not a member of this project")

    query = select(Worker)

    if project_id:
        query = query.where(Worker.project_id == project_id)
    elif current_user.global_role.value != "ADMIN":
        query = query.where(Worker.project_id.in_(project_ids))

    if platform:
        query = query.where(Worker.capabilities.contains([platform]))
    if status:
        query = query.where(Worker.status == status)

    query = query.order_by(desc(Worker.created_at)).limit(limit).offset(offset)

    result = await db.execute(query)
    workers = result.scalars().all()

    # Count total
    count_query = select(func.count(Worker.id))
    if project_id:
        count_query = count_query.where(Worker.project_id == project_id)
    elif current_user.global_role.value != "ADMIN":
        count_query = count_query.where(Worker.project_id.in_(project_ids))
    count_result = await db.execute(count_query)
    total = count_result.scalar()

    # Add project names
    worker_responses = []
    for worker in workers:
        project = await db.get(Project, worker.project_id) if worker.project_id else None
        worker_responses.append(WorkerResponse(
            **WorkerResponse.model_validate(worker).model_dump(),
            project_name=project.name if project else None,
        ))

    return WorkerListResponse(
        workers=worker_responses,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{worker_id}", response_model=WorkerResponse)
async def get_worker(
    worker_id: UUID,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get worker by ID."""
    worker = await db.get(Worker, worker_id)
    if not worker:
        raise HTTPException(status_code=404, detail="Worker not found")

    if current_user.global_role.value != "ADMIN" and worker.project_id:
        member = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == worker.project_id,
                ProjectMember.user_id == current_user.id,
            )
        )
        if not member.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="Not a member of this worker's project")

    project = await db.get(Project, worker.project_id) if worker.project_id else None

    return WorkerResponse(
        **WorkerResponse.model_validate(worker).model_dump(),
        project_name=project.name if project else None,
    )


@router.put("/{worker_id}", response_model=WorkerResponse)
async def update_worker(
    worker_id: UUID,
    request: WorkerUpdate,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Update worker."""
    if current_user.global_role.value != "ADMIN":
        raise HTTPException(status_code=403, detail="Admin access required")

    worker = await db.get(Worker, worker_id)
    if not worker:
        raise HTTPException(status_code=404, detail="Worker not found")

    if request.name is not None:
        # Check name uniqueness
        existing = await db.execute(
            select(Worker).where(Worker.name == request.name, Worker.id != worker_id)
        )
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=400, detail="Worker with this name already exists")
        worker.name = request.name
    if request.platform is not None:
        worker.platform = request.platform
    if request.project_id is not None:
        worker.project_id = request.project_id
    if request.max_load is not None:
        worker.max_load = request.max_load
    if request.labels is not None:
        worker.labels = request.labels
    if request.capabilities is not None:
        worker.capabilities = request.capabilities
    if request.status is not None:
        worker.status = WorkerStatus(request.status)

    await db.commit()
    await db.refresh(worker)

    return WorkerResponse.model_validate(worker)


@router.delete("/{worker_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_worker(
    worker_id: UUID,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Delete worker."""
    if current_user.global_role.value != "ADMIN":
        raise HTTPException(status_code=403, detail="Admin access required")

    worker = await db.get(Worker, worker_id)
    if not worker:
        raise HTTPException(status_code=404, detail="Worker not found")

    # Check if worker has active builds
    active_builds = await db.execute(
        select(func.count(Build.id)).where(
            Build.worker_id == worker_id,
            Build.status.in_([BuildStatus.QUEUED, BuildStatus.RUNNING]),
        )
    )
    if active_builds.scalar() > 0:
        raise HTTPException(status_code=400, detail="Worker has active builds")

    await db.delete(worker)
    await db.commit()


@router.post("/{worker_id}/heartbeat", response_model=WorkerHeartbeatResponse)
async def worker_heartbeat(
    worker_id: UUID,
    request: WorkerHeartbeatRequest,
    db: AsyncSession = Depends(get_db),
):
    """Worker heartbeat endpoint (called by worker process)."""
    # In production, this would use worker-specific auth (API key, JWT, etc.)
    # For now, we accept any heartbeat

    worker = await db.get(Worker, worker_id)
    if not worker:
        raise HTTPException(status_code=404, detail="Worker not found")

    # Process heartbeat async
    task = process_worker_heartbeat_task.delay(
        str(worker_id),
        request.status.value,
        request.current_load,
        request.metrics,
    )

    # Get queue info
    queued_builds = await db.execute(
        select(func.count(Build.id)).where(
            Build.worker_id == worker_id,
            Build.status == BuildStatus.QUEUED,
        )
    )

    return WorkerHeartbeatResponse(
        worker_id=str(worker_id),
        status=worker.status,
        current_load=worker.current_load,
        max_load=worker.max_load,
        queued_builds=queued_builds.scalar() or 0,
        next_action="poll" if (queued_builds.scalar() or 0) > 0 else "idle",
    )


@router.post("/{worker_id}/queue", response_model=WorkerQueueResponse)
async def get_worker_queue(
    worker_id: UUID,
    request: WorkerQueueRequest,
    db: AsyncSession = Depends(get_db),
):
    """Get next build for worker to process."""
    worker = await db.get(Worker, worker_id)
    if not worker:
        raise HTTPException(status_code=404, detail="Worker not found")

    if worker.status not in (WorkerStatus.IDLE, WorkerStatus.BUSY):
        raise HTTPException(status_code=400, detail="Worker not available")

    if worker.current_load >= worker.max_load:
        return WorkerQueueResponse(
            build=None,
            message="Worker at max capacity",
        )

    # Find next queued build for this worker's platform/project
    query = select(Build).where(
        Build.status == BuildStatus.QUEUED,
        Build.platform == worker.platform,
    )

    if worker.project_id:
        query = query.where(Build.project_id == worker.project_id)

    # Filter by labels if specified
    if request.labels:
        # Build labels matching logic
        pass

    query = query.order_by(Build.priority.desc(), Build.created_at).limit(1)

    result = await db.execute(query)
    build = result.scalar_one_or_none()

    if not build:
        return WorkerQueueResponse(
            build=None,
            message="No builds in queue",
        )

    # Assign build to worker
    build.worker_id = worker.id
    build.status = BuildStatus.RUNNING
    build.started_at = datetime.now(timezone.utc)
    worker.current_load += 1
    worker.status = WorkerStatus.BUSY
    worker.last_heartbeat = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(build)

    return WorkerQueueResponse(
        build=build,
        message="Build assigned",
    )


@router.get("/{worker_id}/metrics", response_model=WorkerMetricsResponse)
async def get_worker_metrics(
    worker_id: UUID,
    days: int = Query(7, ge=1, le=30),
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get worker performance metrics."""
    worker = await db.get(Worker, worker_id)
    if not worker:
        raise HTTPException(status_code=404, detail="Worker not found")

    if current_user.global_role.value != "ADMIN" and worker.project_id:
        member = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == worker.project_id,
                ProjectMember.user_id == current_user.id,
            )
        )
        if not member.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="Not a member of this worker's project")

    since = datetime.now(timezone.utc) - timedelta(days=days)

    # Build stats
    build_stats = await db.execute(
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
        .where(Build.worker_id == worker_id, Build.created_at >= since)
    )
    bs = build_stats.one()

    # Hourly distribution
    hourly_result = await db.execute(
        select(
            func.extract('hour', Build.started_at).label("hour"),
            func.count(Build.id).label("count"),
        )
        .where(Build.worker_id == worker_id, Build.started_at >= since)
        .group_by(func.extract('hour', Build.started_at))
    )
    hourly = {int(row.hour): row.count for row in hourly_result if row.hour is not None}

    return WorkerMetricsResponse(
        worker_id=str(worker_id),
        worker_name=worker.name,
        days=days,
        total_builds=bs.total or 0,
        successful_builds=bs.success or 0,
        failed_builds=bs.failed or 0,
        success_rate=round((bs.success or 0) / max(bs.total or 1, 1) * 100, 1),
        avg_duration_seconds=round(bs.avg_duration or 0, 1),
        hourly_distribution=hourly,
        current_load=worker.current_load,
        max_load=worker.max_load,
        uptime_percentage=100.0,  # Would calculate from heartbeats
    )


@router.get("/stats/summary")
async def get_workers_summary(
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get worker summary statistics."""
    if current_user.global_role.value != "ADMIN":
        raise HTTPException(status_code=403, detail="Admin access required")

    summary = await db.execute(
        select(
            Worker.status,
            Worker.platform,
            func.count(Worker.id).label("count"),
            func.sum(Worker.current_load).label("total_load"),
            func.sum(Worker.max_load).label("total_capacity"),
        )
        .group_by(Worker.status, Worker.platform)
    )

    return {
        "by_status_platform": [
            {
                "status": row.status.value,
                "platform": row.platform.value,
                "count": row.count,
                "total_load": row.total_load or 0,
                "total_capacity": row.total_capacity or 0,
                "utilization": round((row.total_load or 0) / max(row.total_capacity or 1, 1) * 100, 1),
            }
            for row in summary
        ],
    }