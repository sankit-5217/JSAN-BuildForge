"""OTA (Over-the-Air) Update API routes."""
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status, Request
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.api.deps import (
    require_auth,
    get_project_or_404,
    require_project_admin,
    require_project_developer,
    require_project_viewer,
)
from app.models import (
    Project,
    OTAUpdate,
    OTAStatus,
    OTAPlatform,
    Artifact,
    Build,
    AuditLog,
)
from app.schemas import (
    OTAUpdateCreate,
    OTAUpdateUpdate,
    OTAUpdateResponse,
    OTAUpdateListResponse,
    OTACheckRequest,
    OTACheckResponse,
    OTAInstallRequest,
    OTAInstallResponse,
)
from app.services.storage import storage_service

router = APIRouter()


@router.post("/projects/{project_id}/ota", response_model=OTAUpdateResponse, status_code=status.HTTP_201_CREATED)
async def create_ota_update(
    project_id: UUID,
    request: OTAUpdateCreate,
    member: ProjectMember = Depends(require_project_developer),
    db: AsyncSession = Depends(get_db),
):
    """Create a new OTA update."""
    project = await get_project_or_404(project_id, db)

    # Validate artifact
    artifact = await db.get(Artifact, request.artifact_id)
    if not artifact or artifact.project_id != project.id:
        raise HTTPException(status_code=404, detail="Artifact not found in this project")

    # Validate build if provided
    if request.build_id:
        build = await db.get(Build, request.build_id)
        if not build or build.project_id != project.id:
            raise HTTPException(status_code=404, detail="Build not found in this project")

    # Check for existing version on same platform
    existing = await db.execute(
        select(OTAUpdate).where(
            OTAUpdate.project_id == project.id,
            OTAUpdate.platform == request.platform,
            OTAUpdate.version == request.version,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="OTA update with this version already exists for this platform")

    ota = OTAUpdate(
        project_id=project.id,
        platform=request.platform,
        version=request.version,
        build_number=request.build_number,
        title=request.title,
        description=request.description,
        release_notes=request.release_notes,
        artifact_id=request.artifact_id,
        build_id=request.build_id,
        min_app_version=request.min_app_version,
        max_app_version=request.max_app_version,
        is_mandatory=request.is_mandatory,
        rollout_percentage=request.rollout_percentage,
        target_conditions=request.target_conditions,
        status=OTAStatus.DRAFT,
        created_by_id=member.user_id,
    )
    db.add(ota)
    await db.commit()
    await db.refresh(ota)

    # Audit log
    audit = AuditLog(
        project_id=project.id,
        user_id=member.user_id,
        action="ota.create",
        resource_type="ota_update",
        resource_id=str(ota.id),
        details={"version": request.version, "platform": request.platform.value},
    )
    db.add(audit)
    await db.commit()

    return OTAUpdateResponse.model_validate(ota)


@router.get("/projects/{project_id}/ota", response_model=OTAUpdateListResponse)
async def list_ota_updates(
    project_id: UUID,
    platform: Optional[OTAPlatform] = Query(None),
    status_filter: Optional[OTAStatus] = Query(None, alias="status"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    member: ProjectMember = Depends(require_project_viewer),
    db: AsyncSession = Depends(get_db),
):
    """List OTA updates for a project."""
    project = await get_project_or_404(project_id, db)

    query = select(OTAUpdate).where(OTAUpdate.project_id == project.id)

    if platform:
        query = query.where(OTAUpdate.platform == platform)
    if status_filter:
        query = query.where(OTAUpdate.status == status_filter)

    query = query.order_by(desc(OTAUpdate.created_at)).limit(limit).offset(offset)

    result = await db.execute(query)
    otas = result.scalars().all()

    # Count total
    count_result = await db.execute(
        select(func.count(OTAUpdate.id)).where(OTAUpdate.project_id == project.id)
    )
    total = count_result.scalar()

    # Add relations
    ota_responses = []
    for ota in otas:
        artifact = await db.get(Artifact, ota.artifact_id)
        build = await db.get(Build, ota.build_id) if ota.build_id else None
        created_by = await db.get(User, ota.created_by_id)
        published_by = await db.get(User, ota.published_by_id) if ota.published_by_id else None

        ota_responses.append(OTAUpdateResponse(
            **OTAUpdateResponse.model_validate(ota).model_dump(),
            artifact_name=artifact.name if artifact else None,
            artifact_file_size=artifact.file_size if artifact else None,
            build_number=build.number if build else None,
            created_by_name=created_by.name if created_by else None,
            published_by_name=published_by.name if published_by else None,
        ))

    return OTAUpdateListResponse(
        updates=ota_responses,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/projects/{project_id}/ota/{ota_id}", response_model=OTAUpdateResponse)
async def get_ota_update(
    project_id: UUID,
    ota_id: UUID,
    member: ProjectMember = Depends(require_project_viewer),
    db: AsyncSession = Depends(get_db),
):
    """Get OTA update by ID."""
    project = await get_project_or_404(project_id, db)

    ota = await db.get(OTAUpdate, ota_id)
    if not ota or ota.project_id != project.id:
        raise HTTPException(status_code=404, detail="OTA update not found")

    artifact = await db.get(Artifact, ota.artifact_id)
    build = await db.get(Build, ota.build_id) if ota.build_id else None
    created_by = await db.get(User, ota.created_by_id)
    published_by = await db.get(User, ota.published_by_id) if ota.published_by_id else None

    return OTAUpdateResponse(
        **OTAUpdateResponse.model_validate(ota).model_dump(),
        artifact_name=artifact.name if artifact else None,
        artifact_file_size=artifact.file_size if artifact else None,
        build_number=build.number if build else None,
        created_by_name=created_by.name if created_by else None,
        published_by_name=published_by.name if published_by else None,
    )


@router.put("/projects/{project_id}/ota/{ota_id}", response_model=OTAUpdateResponse)
async def update_ota_update(
    project_id: UUID,
    ota_id: UUID,
    request: OTAUpdateUpdate,
    member: ProjectMember = Depends(require_project_developer),
    db: AsyncSession = Depends(get_db),
):
    """Update OTA update."""
    project = await get_project_or_404(project_id, db)

    ota = await db.get(OTAUpdate, ota_id)
    if not ota or ota.project_id != project.id:
        raise HTTPException(status_code=404, detail="OTA update not found")

    if request.title is not None:
        ota.title = request.title
    if request.description is not None:
        ota.description = request.description
    if request.release_notes is not None:
        ota.release_notes = request.release_notes
    if request.min_app_version is not None:
        ota.min_app_version = request.min_app_version
    if request.max_app_version is not None:
        ota.max_app_version = request.max_app_version
    if request.is_mandatory is not None:
        ota.is_mandatory = request.is_mandatory
    if request.rollout_percentage is not None:
        ota.rollout_percentage = request.rollout_percentage
    if request.target_conditions is not None:
        ota.target_conditions = request.target_conditions
    if request.status is not None:
        old_status = ota.status
        ota.status = OTAStatus(request.status)
        if request.status == OTAStatus.PUBLISHED.value and old_status != OTAStatus.PUBLISHED:
            from datetime import datetime, timezone
            ota.published_at = datetime.now(timezone.utc)
            ota.published_by_id = member.user_id

    await db.commit()
    await db.refresh(ota)

    return OTAUpdateResponse.model_validate(ota)


@router.delete("/projects/{project_id}/ota/{ota_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_ota_update(
    project_id: UUID,
    ota_id: UUID,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Delete OTA update (only if DRAFT)."""
    project = await get_project_or_404(project_id, db)

    ota = await db.get(OTAUpdate, ota_id)
    if not ota or ota.project_id != project.id:
        raise HTTPException(status_code=404, detail="OTA update not found")

    if ota.status not in (OTAStatus.DRAFT, OTAStatus.ROLLED_BACK):
        raise HTTPException(status_code=400, detail="Can only delete DRAFT or ROLLED_BACK OTA updates")

    # Audit log
    audit = AuditLog(
        project_id=project.id,
        user_id=member.user_id,
        action="ota.delete",
        resource_type="ota_update",
        resource_id=str(ota.id),
        details={"version": ota.version, "platform": ota.platform.value},
    )
    db.add(audit)

    await db.delete(ota)
    await db.commit()


@router.post("/projects/{project_id}/ota/{ota_id}/publish", response_model=OTAUpdateResponse)
async def publish_ota_update(
    project_id: UUID,
    ota_id: UUID,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Publish OTA update."""
    project = await get_project_or_404(project_id, db)

    ota = await db.get(OTAUpdate, ota_id)
    if not ota or ota.project_id != project.id:
        raise HTTPException(status_code=404, detail="OTA update not found")

    if ota.status not in (OTAStatus.DRAFT, OTAStatus.ROLLED_BACK):
        raise HTTPException(status_code=400, detail="Can only publish DRAFT or ROLLED_BACK OTA updates")

    from datetime import datetime, timezone
    ota.status = OTAStatus.PUBLISHED
    ota.published_at = datetime.now(timezone.utc)
    ota.published_by_id = member.user_id

    await db.commit()
    await db.refresh(ota)

    # Audit log
    audit = AuditLog(
        project_id=project.id,
        user_id=member.user_id,
        action="ota.publish",
        resource_type="ota_update",
        resource_id=str(ota.id),
        details={"version": ota.version, "platform": ota.platform.value},
    )
    db.add(audit)
    await db.commit()

    return OTAUpdateResponse.model_validate(ota)


@router.post("/projects/{project_id}/ota/{ota_id}/rollback", response_model=OTAUpdateResponse)
async def rollback_ota_update(
    project_id: UUID,
    ota_id: UUID,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Rollback OTA update."""
    project = await get_project_or_404(project_id, db)

    ota = await db.get(OTAUpdate, ota_id)
    if not ota or ota.project_id != project.id:
        raise HTTPException(status_code=404, detail="OTA update not found")

    if ota.status != OTAStatus.PUBLISHED:
        raise HTTPException(status_code=400, detail="Can only rollback PUBLISHED OTA updates")

    ota.status = OTAStatus.ROLLED_BACK

    await db.commit()
    await db.refresh(ota)

    # Audit log
    audit = AuditLog(
        project_id=project.id,
        user_id=member.user_id,
        action="ota.rollback",
        resource_type="ota_update",
        resource_id=str(ota.id),
        details={"version": ota.version, "platform": ota.platform.value},
    )
    db.add(audit)
    await db.commit()

    return OTAUpdateResponse.model_validate(ota)


# Client-facing OTA check endpoint (no auth required, uses app credentials)
@router.post("/ota/check", response_model=OTACheckResponse)
async def check_ota_update(
    request: OTACheckRequest,
    db: AsyncSession = Depends(get_db),
):
    """Check for available OTA update (client endpoint)."""
    # Find project by slug or ID
    project = await db.get(Project, request.project_id) if request.project_id else None
    if not project and request.project_slug:
        result = await db.execute(
            select(Project).where(Project.slug == request.project_slug)
        )
        project = result.scalar_one_or_none()

    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Find matching OTA update
    query = select(OTAUpdate).where(
        OTAUpdate.project_id == project.id,
        OTAUpdate.platform == request.platform,
        OTAUpdate.status == OTAStatus.PUBLISHED,
    )

    # Version filtering
    if request.current_version:
        query = query.where(OTAUpdate.version > request.current_version)
        if request.min_app_version:
            query = query.where(OTAUpdate.min_app_version <= request.current_version)
        if request.max_app_version:
            query = query.where(OTAUpdate.max_app_version >= request.current_version)

    # Rollout percentage - simple hash-based selection
    if request.rollout_hash:
        import hashlib
        hash_val = int(hashlib.md5(request.rollout_hash.encode()).hexdigest(), 16)
        rollout_bucket = hash_val % 100
        query = query.where(
            (OTAUpdate.rollout_percentage == 100) |
            (OTAUpdate.rollout_percentage > rollout_bucket)
        )

    # Target conditions (simplified - would evaluate against request.device_info)
    # For now, we just order by version desc and take first
    query = query.order_by(desc(OTAUpdate.version)).limit(1)

    result = await db.execute(query)
    ota = result.scalar_one_or_none()

    if not ota:
        return OTACheckResponse(
            has_update=False,
            message="No update available",
        )

    # Get artifact for download URL
    artifact = await db.get(Artifact, ota.artifact_id)
    download_url = None
    if artifact:
        download_url = await storage_service.generate_download_url(
            artifact.storage_key,
            expires_in=3600,
        )

    return OTACheckResponse(
        has_update=True,
        update=OTAUpdateResponse(
            **OTAUpdateResponse.model_validate(ota).model_dump(),
            artifact_name=artifact.name if artifact else None,
            artifact_file_size=artifact.file_size if artifact else None,
            build_number=None,
            created_by_name=None,
            published_by_name=None,
        ),
        download_url=download_url,
        is_mandatory=ota.is_mandatory,
    )


@router.post("/ota/install", response_model=OTAInstallResponse)
async def report_ota_install(
    request: OTAInstallRequest,
    db: AsyncSession = Depends(get_db),
):
    """Report OTA installation result (client endpoint)."""
    ota = await db.get(OTAUpdate, request.ota_id)
    if not ota:
        raise HTTPException(status_code=404, detail="OTA update not found")

    # In a real implementation, you'd track installations in a separate table
    # For now, just log it
    audit = AuditLog(
        project_id=ota.project_id,
        user_id=None,  # Would be device/user identifier
        action="ota.install",
        resource_type="ota_update",
        resource_id=str(ota.id),
        details={
            "status": request.status,
            "device_id": request.device_id,
            "app_version": request.app_version,
            "error": request.error,
        },
    )
    db.add(audit)
    await db.commit()

    return OTAInstallResponse(
        success=True,
        message="Installation reported",
    )


@router.get("/projects/{project_id}/ota/stats")
async def get_ota_stats(
    project_id: UUID,
    member: ProjectMember = Depends(require_project_viewer),
    db: AsyncSession = Depends(get_db),
):
    """Get OTA statistics."""
    project = await get_project_or_404(project_id, db)

    stats = await db.execute(
        select(
            OTAUpdate.platform,
            OTAUpdate.status,
            func.count(OTAUpdate.id).label("count"),
        )
        .where(OTAUpdate.project_id == project.id)
        .group_by(OTAUpdate.platform, OTAUpdate.status)
    )

    platform_stats = {}
    for row in stats:
        if row.platform.value not in platform_stats:
            platform_stats[row.platform.value] = {}
        platform_stats[row.platform.value][row.status.value] = row.count

    return {
        "project_id": str(project.id),
        "by_platform": platform_stats,
    }