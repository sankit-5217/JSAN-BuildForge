"""Build API routes."""
from datetime import datetime, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.api.deps import (
    get_current_user,
    require_auth,
    require_admin,
    get_project_or_404,
    require_project_admin,
    require_project_developer,
    require_project_viewer,
)
from app.models import (
    Project,
    Build,
    BuildStatus,
    BuildTrigger,
    BuildEnvironment,
    BuildLog,
    Worker,
    WorkerStatus,
    ProjectMember,
    ProjectRole,
)
from app.schemas import (
    BuildTriggerRequest,
    BuildTriggerResponse,
    BuildLogResponse,
    BuildResponse,
    BuildListResponse,
    BuildCancelRequest,
    BuildRetryRequest,
    WorkerRegisterRequest,
    WorkerHeartbeatRequest,
    WorkerResponse,
    WorkerListResponse,
    WorkerMetricResponse,
    BuildQueueResponse,
    QueuedBuildResponse,
)
from app.tasks.build_tasks import execute_build
from app.tasks.scheduled_tasks import schedule_build, retry_build, cancel_build
from app.tasks.worker_tasks import register_worker, worker_heartbeat

router = APIRouter()


@router.post("/trigger", response_model=BuildTriggerResponse, status_code=status.HTTP_201_CREATED)
async def trigger_build(
    request: BuildTriggerRequest,
    member: ProjectMember = Depends(require_project_developer),
    db: AsyncSession = Depends(get_db),
):
    """Trigger a new build."""
    project = await get_project_or_404(request.project_id, db)

    # Get next build number
    result = await db.execute(
        select(func.max(Build.number)).where(Build.project_id == project.id)
    )
    max_number = result.scalar() or 0

    build = Build(
        project_id=project.id,
        number=max_number + 1,
        status=BuildStatus.PENDING,
        trigger=BuildTrigger.API,
        environment=BuildEnvironment(request.environment),
        branch=request.branch,
        commit_sha=request.commit_sha,
        commit_message=request.commit_message,
        commit_author=request.commit_author,
        pr_number=request.pr_number,
        pr_url=request.pr_url,
        triggered_by_id=member.user_id,
        build_template_id=request.build_template_id,
    )
    db.add(build)
    await db.commit()
    await db.refresh(build)

    # Queue build execution
    execute_build.delay(str(build.id))

    return BuildTriggerResponse(
        build_id=build.id,
        build_number=build.number,
        status=build.status.value,
        message="Build queued successfully",
    )


@router.get("", response_model=BuildListResponse)
async def list_builds(
    project_id: Optional[UUID] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    trigger_filter: Optional[str] = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """List builds with filters."""
    query = select(Build)
    count_query = select(func.count(Build.id))

    # Filter by project access
    if project_id:
        project = await get_project_or_404(project_id, db)
        query = query.where(Build.project_id == project_id)
        count_query = count_query.where(Build.project_id == project_id)
    elif current_user.global_role != GlobalRole.ADMIN:
        # Get projects user is member of
        member_subquery = select(ProjectMember.project_id).where(ProjectMember.user_id == current_user.id)
        query = query.where(Build.project_id.in_(member_subquery))
        count_query = count_query.where(Build.project_id.in_(member_subquery))

    if status_filter:
        query = query.where(Build.status == status_filter)
        count_query = count_query.where(Build.status == status_filter)

    if trigger_filter:
        query = query.where(Build.trigger == trigger_filter)
        count_query = count_query.where(Build.trigger == trigger_filter)

    query = query.order_by(desc(Build.created_at)).limit(limit).offset(offset)

    result = await db.execute(query)
    builds = result.scalars().all()

    count_result = await db.execute(count_query)
    total = count_result.scalar()

    # Add relations
    build_responses = []
    for build in builds:
        # Get project info
        project = await db.get(Project, build.project_id)
        # Get triggered by user
        triggered_by = await db.get(User, build.triggered_by_id)
        # Get worker
        worker = await db.get(Worker, build.worker_id) if build.worker_id else None
        # Get artifact count
        from app.models.artifact import Artifact
        artifact_count_result = await db.execute(
            select(func.count(Artifact.id)).where(Artifact.build_id == build.id)
        )
        artifact_count = artifact_count_result.scalar() or 0

        build_responses.append(BuildResponse(
            **BuildResponse.model_validate(build).model_dump(),
            project_name=project.name if project else None,
            project_slug=project.slug if project else None,
            triggered_by_name=triggered_by.name if triggered_by else None,
            worker_name=worker.name if worker else None,
            artifact_count=artifact_count,
        ))

    return BuildListResponse(
        builds=build_responses,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{build_id}", response_model=BuildResponse)
async def get_build(
    build_id: UUID,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get build by ID."""
    result = await db.execute(select(Build).where(Build.id == build_id))
    build = result.scalar_one_or_none()
    if not build:
        raise HTTPException(status_code=404, detail="Build not found")

    # Check project access
    if current_user.global_role != GlobalRole.ADMIN:
        member = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == build.project_id,
                ProjectMember.user_id == current_user.id,
            )
        )
        if not member.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="Not a member of this project")

    # Get relations
    project = await db.get(Project, build.project_id)
    triggered_by = await db.get(User, build.triggered_by_id)
    worker = await db.get(Worker, build.worker_id) if build.worker_id else None
    from app.models.artifact import Artifact
    artifact_count_result = await db.execute(
        select(func.count(Artifact.id)).where(Artifact.build_id == build.id)
    )
    artifact_count = artifact_count_result.scalar() or 0

    return BuildResponse(
        **BuildResponse.model_validate(build).model_dump(),
        project_name=project.name if project else None,
        project_slug=project.slug if project else None,
        triggered_by_name=triggered_by.name if triggered_by else None,
        worker_name=worker.name if worker else None,
        artifact_count=artifact_count,
    )


@router.get("/{build_id}/logs", response_model=List[BuildLogResponse])
async def get_build_logs(
    build_id: UUID,
    from_sequence: int = Query(0, ge=0),
    limit: int = Query(1000, ge=1, le=5000),
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get build logs."""
    build = await db.get(Build, build_id)
    if not build:
        raise HTTPException(status_code=404, detail="Build not found")

    # Check project access
    if current_user.global_role != GlobalRole.ADMIN:
        member = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == build.project_id,
                ProjectMember.user_id == current_user.id,
            )
        )
        if not member.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="Not a member of this project")

    result = await db.execute(
        select(BuildLog)
        .where(BuildLog.build_id == build_id, BuildLog.sequence > from_sequence)
        .order_by(BuildLog.sequence)
        .limit(limit)
    )
    return [BuildLogResponse.model_validate(log) for log in result.scalars().all()]


@router.post("/{build_id}/cancel", response_model=BuildResponse)
async def cancel_build_endpoint(
    build_id: UUID,
    request: BuildCancelRequest,
    member: ProjectMember = Depends(require_project_developer),
    db: AsyncSession = Depends(get_db),
):
    """Cancel a build."""
    build = await db.get(Build, build_id)
    if not build:
        raise HTTPException(status_code=404, detail="Build not found")

    if build.project_id != member.project_id:
        raise HTTPException(status_code=403, detail="Not a member of this project")

    if build.status in (BuildStatus.SUCCESS, BuildStatus.FAILED, BuildStatus.CANCELLED):
        raise HTTPException(status_code=400, detail=f"Cannot cancel build with status {build.status.value}")

    # Queue cancellation
    cancel_build.delay(str(build_id))

    # Update status immediately
    build.status = BuildStatus.CANCELLED
    build.finished_at = datetime.now(timezone.utc)
    build.error_message = request.reason or "Build cancelled by user"
    await db.commit()
    await db.refresh(build)

    return BuildResponse.model_validate(build)


@router.post("/{build_id}/retry", response_model=BuildTriggerResponse)
async def retry_build_endpoint(
    build_id: UUID,
    request: BuildRetryRequest,
    member: ProjectMember = Depends(require_project_developer),
    db: AsyncSession = Depends(get_db),
):
    """Retry a failed or cancelled build."""
    build = await db.get(Build, build_id)
    if not build:
        raise HTTPException(status_code=404, detail="Build not found")

    if build.project_id != member.project_id:
        raise HTTPException(status_code=403, detail="Not a member of this project")

    if build.status not in (BuildStatus.FAILED, BuildStatus.CANCELLED):
        raise HTTPException(status_code=400, detail=f"Cannot retry build with status {build.status.value}")

    result = await retry_build.delay(str(build_id), str(member.user_id))
    new_build_id = result.get()

    new_build = await db.get(Build, new_build_id)
    return BuildTriggerResponse(
        build_id=new_build.id,
        build_number=new_build.number,
        status=new_build.status.value,
        message="Build retry queued",
    )


# Worker endpoints
@router.post("/workers/register", response_model=WorkerResponse, status_code=status.HTTP_201_CREATED)
async def register_worker_endpoint(
    request: WorkerRegisterRequest,
    db: AsyncSession = Depends(get_db),
):
    """Register a new worker."""
    result = await register_worker.delay(
        name=request.name,
        capabilities=request.capabilities,
        max_parallel=request.max_parallel,
        system_info=request.system_info,
    )
    worker_id = result.get()

    worker = await db.get(Worker, worker_id)
    return WorkerResponse.model_validate(worker)


@router.post("/workers/{worker_id}/heartbeat", response_model=WorkerResponse)
async def worker_heartbeat_endpoint(
    worker_id: UUID,
    request: WorkerHeartbeatRequest,
    db: AsyncSession = Depends(get_db),
):
    """Worker heartbeat."""
    result = await worker_heartbeat.delay(
        worker_id=str(worker_id),
        capabilities=request.capabilities,
        system_info=request.system_info,
    )
    worker_id = result.get()

    worker = await db.get(Worker, worker_id)
    return WorkerResponse.model_validate(worker)


@router.get("/workers", response_model=WorkerListResponse)
async def list_workers(
    status_filter: Optional[str] = Query(None, alias="status"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all workers (admin only)."""
    query = select(Worker)
    count_query = select(func.count(Worker.id))

    if status_filter:
        query = query.where(Worker.status == status_filter)
        count_query = count_query.where(Worker.status == status_filter)

    query = query.order_by(Worker.created_at.desc()).limit(limit).offset(offset)

    result = await db.execute(query)
    workers = result.scalars().all()

    count_result = await db.execute(count_query)
    total = count_result.scalar()

    # Add active builds
    worker_responses = []
    for worker in workers:
        active_builds_result = await db.execute(
            select(Build).where(
                Build.worker_id == worker.id,
                Build.status.in_([BuildStatus.QUEUED, BuildStatus.RUNNING]),
            )
        )
        active_builds = [
            {
                "id": str(b.id),
                "project_id": str(b.project_id),
                "number": b.number,
                "status": b.status.value,
            }
            for b in active_builds_result.scalars().all()
        ]

        worker_responses.append(WorkerResponse(
            **WorkerResponse.model_validate(worker).model_dump(),
            active_builds=active_builds,
        ))

    return WorkerListResponse(
        workers=worker_responses,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/workers/{worker_id}/metrics", response_model=List[WorkerMetricResponse])
async def get_worker_metrics(
    worker_id: UUID,
    hours: int = Query(24, ge=1, le=168),
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get worker metrics."""
    worker = await db.get(Worker, worker_id)
    if not worker:
        raise HTTPException(status_code=404, detail="Worker not found")

    from datetime import timedelta
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)

    from app.models.build import WorkerMetric
    result = await db.execute(
        select(WorkerMetric)
        .where(WorkerMetric.worker_id == worker_id, WorkerMetric.timestamp >= cutoff)
        .order_by(WorkerMetric.timestamp)
    )
    return [WorkerMetricResponse.model_validate(m) for m in result.scalars().all()]


@router.get("/queue", response_model=BuildQueueResponse)
async def get_build_queue(
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get build queue status (admin only)."""
    # Queued builds
    queued_result = await db.execute(
        select(Build)
        .where(Build.status == BuildStatus.QUEUED)
        .order_by(Build.queued_at)
    )
    queued_builds = queued_result.scalars().all()

    # Running builds
    running_result = await db.execute(
        select(Build)
        .where(Build.status == BuildStatus.RUNNING)
        .order_by(Build.started_at)
    )
    running_builds = running_result.scalars().all()

    queued_responses = []
    for i, build in enumerate(queued_builds):
        project = await db.get(Project, build.project_id)
        queued_responses.append(QueuedBuildResponse(
            build_id=build.id,
            project_id=build.project_id,
            project_name=project.name if project else "Unknown",
            project_slug=project.slug if project else "unknown",
            build_number=build.number,
            branch=build.branch,
            trigger=build.trigger.value,
            environment=build.environment.value,
            queued_at=build.queued_at or build.created_at,
            position=i + 1,
        ))

    running_responses = []
    for build in running_builds:
        project = await db.get(Project, build.project_id)
        running_responses.append(QueuedBuildResponse(
            build_id=build.id,
            project_id=build.project_id,
            project_name=project.name if project else "Unknown",
            project_slug=project.slug if project else "unknown",
            build_number=build.number,
            branch=build.branch,
            trigger=build.trigger.value,
            environment=build.environment.value,
            queued_at=build.started_at or build.created_at,
            position=0,
        ))

    return BuildQueueResponse(
        queued=queued_responses,
        running=running_responses,
        total_queued=len(queued_responses),
        total_running=len(running_responses),
    )