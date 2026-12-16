"""Release API routes."""
from datetime import datetime, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func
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
    Release,
    ReleaseStatus,
    ReleaseArtifact,
    ReleaseApproval,
    Artifact,
    Build,
    QualityGateResult,
    ProjectMember,
    User,
)
from app.schemas import (
    ReleaseCreate,
    ReleaseUpdate,
    ReleaseApprovalRequest,
    ReleaseArtifactAdd,
    ReleaseResponse,
    ReleaseListResponse,
    ReleaseArtifactResponse,
    ReleaseApprovalResponse,
    QualityGateResultCreate,
    QualityGateResultResponse,
)
from app.tasks.notification_tasks import notify_release_approval_required

router = APIRouter()


@router.post("", response_model=ReleaseResponse, status_code=status.HTTP_201_CREATED)
async def create_release(
    request: ReleaseCreate,
    member: ProjectMember = Depends(require_project_developer),
    db: AsyncSession = Depends(get_db),
):
    """Create a new release."""
    project = await get_project_or_404(member.project_id, db)

    # Check if version already exists
    result = await db.execute(
        select(Release).where(
            Release.project_id == project.id,
            Release.version == request.version,
        )
    )
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Release version already exists")

    # Validate build if provided
    if request.build_id:
        build = await db.get(Build, request.build_id)
        if not build or build.project_id != project.id:
            raise HTTPException(status_code=404, detail="Build not found in this project")

    release = Release(
        project_id=project.id,
        version=request.version,
        title=request.title,
        changelog=request.changelog,
        build_id=request.build_id,
        required_approvals=request.required_approvals,
        approvers=request.approvers,
        status=ReleaseStatus.DRAFT,
        created_by_id=member.user_id,
    )
    db.add(release)
    await db.commit()
    await db.refresh(release)

    return ReleaseResponse.model_validate(release)


@router.get("", response_model=ReleaseListResponse)
async def list_releases(
    project_id: Optional[UUID] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """List releases."""
    query = select(Release)
    count_query = select(func.count(Release.id))

    if project_id:
        project = await get_project_or_404(project_id, db)
        query = query.where(Release.project_id == project_id)
        count_query = count_query.where(Release.project_id == project_id)
    elif current_user.global_role != GlobalRole.ADMIN:
        member_subquery = select(ProjectMember.project_id).where(ProjectMember.user_id == current_user.id)
        query = query.where(Release.project_id.in_(member_subquery))
        count_query = count_query.where(Release.project_id.in_(member_subquery))

    if status_filter:
        query = query.where(Release.status == status_filter)
        count_query = count_query.where(Release.status == status_filter)

    query = query.order_by(desc(Release.created_at)).limit(limit).offset(offset)

    result = await db.execute(query)
    releases = result.scalars().all()

    count_result = await db.execute(count_query)
    total = count_result.scalar()

    # Add relations
    release_responses = []
    for release in releases:
        project = await db.get(Project, release.project_id)
        build = await db.get(Build, release.build_id) if release.build_id else None
        created_by = await db.get(User, release.created_by_id)

        # Get artifacts
        artifacts_result = await db.execute(
            select(ReleaseArtifact, Artifact)
            .join(Artifact, ReleaseArtifact.artifact_id == Artifact.id)
            .where(ReleaseArtifact.release_id == release.id)
            .order_by(ReleaseArtifact.display_order)
        )
        artifacts = artifacts_result.all()

        # Get approvals
        approvals_result = await db.execute(
            select(ReleaseApproval, User)
            .join(User, ReleaseApproval.user_id == User.id)
            .where(ReleaseApproval.release_id == release.id)
        )
        approvals = approvals_result.all()

        release_responses.append(ReleaseResponse(
            **ReleaseResponse.model_validate(release).model_dump(),
            project_name=project.name if project else None,
            project_slug=project.slug if project else None,
            build_number=build.number if build else None,
            created_by_name=created_by.name if created_by else None,
            artifact_count=len(artifacts),
            approvals=[
                {
                    "user_id": str(a.ReleaseApproval.user_id),
                    "user_name": a.User.name,
                    "user_email": a.User.email,
                    "approved": a.ReleaseApproval.approved,
                    "comment": a.ReleaseApproval.comment,
                    "created_at": a.ReleaseApproval.created_at.isoformat(),
                }
                for a in approvals
            ],
        ))

    return ReleaseListResponse(
        releases=release_responses,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{release_id}", response_model=ReleaseResponse)
async def get_release(
    release_id: UUID,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get release by ID."""
    release = await db.get(Release, release_id)
    if not release:
        raise HTTPException(status_code=404, detail="Release not found")

    # Check access
    if current_user.global_role != GlobalRole.ADMIN:
        member = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == release.project_id,
                ProjectMember.user_id == current_user.id,
            )
        )
        if not member.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="Not a member of this project")

    # Get relations
    project = await db.get(Project, release.project_id)
    build = await db.get(Build, release.build_id) if release.build_id else None
    created_by = await db.get(User, release.created_by_id)

    artifacts_result = await db.execute(
        select(ReleaseArtifact, Artifact)
        .join(Artifact, ReleaseArtifact.artifact_id == Artifact.id)
        .where(ReleaseArtifact.release_id == release.id)
        .order_by(ReleaseArtifact.display_order)
    )
    artifacts = artifacts_result.all()

    approvals_result = await db.execute(
        select(ReleaseApproval, User)
        .join(User, ReleaseApproval.user_id == User.id)
        .where(ReleaseApproval.release_id == release.id)
    )
    approvals = approvals_result.all()

    return ReleaseResponse(
        **ReleaseResponse.model_validate(release).model_dump(),
        project_name=project.name if project else None,
        project_slug=project.slug if project else None,
        build_number=build.number if build else None,
        created_by_name=created_by.name if created_by else None,
        artifact_count=len(artifacts),
        approvals=[
            {
                "user_id": str(a.ReleaseApproval.user_id),
                "user_name": a.User.name,
                "user_email": a.User.email,
                "approved": a.ReleaseApproval.approved,
                "comment": a.ReleaseApproval.comment,
                "created_at": a.ReleaseApproval.created_at.isoformat(),
            }
            for a in approvals
        ],
    )


@router.put("/{release_id}", response_model=ReleaseResponse)
async def update_release(
    release_id: UUID,
    request: ReleaseUpdate,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Update release."""
    release = await db.get(Release, release_id)
    if not release:
        raise HTTPException(status_code=404, detail="Release not found")

    if release.project_id != member.project_id:
        raise HTTPException(status_code=403, detail="Release not in this project")

    if request.title is not None:
        release.title = request.title
    if request.changelog is not None:
        release.changelog = request.changelog
    if request.status is not None:
        old_status = release.status
        release.status = ReleaseStatus(request.status)
        if request.status == ReleaseStatus.PUBLISHED.value and old_status != ReleaseStatus.PUBLISHED:
            release.published_at = datetime.now(timezone.utc)
    if request.required_approvals is not None:
        release.required_approvals = request.required_approvals
    if request.approvers is not None:
        release.approvers = request.approvers

    await db.commit()
    await db.refresh(release)

    return ReleaseResponse.model_validate(release)


@router.delete("/{release_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_release(
    release_id: UUID,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Delete release (only if DRAFT)."""
    release = await db.get(Release, release_id)
    if not release:
        raise HTTPException(status_code=404, detail="Release not found")

    if release.project_id != member.project_id:
        raise HTTPException(status_code=403, detail="Release not in this project")

    if release.status not in (ReleaseStatus.DRAFT, ReleaseStatus.REJECTED):
        raise HTTPException(status_code=400, detail="Can only delete DRAFT or REJECTED releases")

    await db.delete(release)
    await db.commit()


# Release Artifacts
@router.post("/{release_id}/artifacts", response_model=ReleaseArtifactResponse, status_code=status.HTTP_201_CREATED)
async def add_release_artifact(
    release_id: UUID,
    request: ReleaseArtifactAdd,
    member: ProjectMember = Depends(require_project_developer),
    db: AsyncSession = Depends(get_db),
):
    """Add artifact to release."""
    release = await db.get(Release, release_id)
    if not release:
        raise HTTPException(status_code=404, detail="Release not found")

    if release.project_id != member.project_id:
        raise HTTPException(status_code=403, detail="Release not in this project")

    artifact = await db.get(Artifact, request.artifact_id)
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")

    if artifact.project_id != member.project_id:
        raise HTTPException(status_code=403, detail="Artifact not in this project")

    # Check if already added
    existing = await db.execute(
        select(ReleaseArtifact).where(
            ReleaseArtifact.release_id == release_id,
            ReleaseArtifact.artifact_id == request.artifact_id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Artifact already added to release")

    release_artifact = ReleaseArtifact(
        release_id=release_id,
        artifact_id=request.artifact_id,
        is_primary=request.is_primary,
        display_order=request.display_order,
    )
    db.add(release_artifact)
    await db.commit()
    await db.refresh(release_artifact)

    return ReleaseArtifactResponse(
        **ReleaseArtifactResponse.model_validate(release_artifact).model_dump(),
        artifact_name=artifact.name,
        artifact_type=artifact.type.value,
        artifact_file_size=artifact.file_size,
        download_url=None,  # Would generate signed URL
    )


@router.get("/{release_id}/artifacts", response_model=List[ReleaseArtifactResponse])
async def list_release_artifacts(
    release_id: UUID,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """List artifacts in a release."""
    release = await db.get(Release, release_id)
    if not release:
        raise HTTPException(status_code=404, detail="Release not found")

    # Check access
    if current_user.global_role != GlobalRole.ADMIN:
        member = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == release.project_id,
                ProjectMember.user_id == current_user.id,
            )
        )
        if not member.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="Not a member of this project")

    result = await db.execute(
        select(ReleaseArtifact, Artifact)
        .join(Artifact, ReleaseArtifact.artifact_id == Artifact.id)
        .where(ReleaseArtifact.release_id == release_id)
        .order_by(ReleaseArtifact.display_order)
    )
    artifacts = result.all()

    return [
        ReleaseArtifactResponse(
            **ReleaseArtifactResponse.model_validate(ra).model_dump(),
            artifact_name=a.name,
            artifact_type=a.type.value,
            artifact_file_size=a.file_size,
            download_url=None,
        )
        for ra, a in artifacts
    ]


@router.delete("/{release_id}/artifacts/{artifact_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_release_artifact(
    release_id: UUID,
    artifact_id: UUID,
    member: ProjectMember = Depends(require_project_developer),
    db: AsyncSession = Depends(get_db),
):
    """Remove artifact from release."""
    result = await db.execute(
        select(ReleaseArtifact).where(
            ReleaseArtifact.release_id == release_id,
            ReleaseArtifact.artifact_id == artifact_id,
        )
    )
    release_artifact = result.scalar_one_or_none()
    if not release_artifact:
        raise HTTPException(status_code=404, detail="Artifact not found in release")

    release = await db.get(Release, release_id)
    if release.project_id != member.project_id:
        raise HTTPException(status_code=403, detail="Release not in this project")

    await db.delete(release_artifact)
    await db.commit()


# Release Approvals
@router.post("/{release_id}/approve", response_model=ReleaseApprovalResponse)
async def approve_release(
    release_id: UUID,
    request: ReleaseApprovalRequest,
    member: ProjectMember = Depends(require_project_developer),
    db: AsyncSession = Depends(get_db),
):
    """Approve or reject a release."""
    release = await db.get(Release, release_id)
    if not release:
        raise HTTPException(status_code=404, detail="Release not found")

    if release.project_id != member.project_id:
        raise HTTPException(status_code=403, detail="Release not in this project")

    if release.status not in (ReleaseStatus.PENDING_APPROVAL, ReleaseStatus.DRAFT):
        raise HTTPException(status_code=400, detail="Release is not in approval state")

    # Check if user is an approver
    if release.approvers:
        approvers = release.approvers if isinstance(release.approvers, list) else []
        if member.user_id not in approvers and member.user.email not in approvers:
            raise HTTPException(status_code=403, detail="User is not an approver for this release")

    # Check if already approved/rejected
    existing = await db.execute(
        select(ReleaseApproval).where(
            ReleaseApproval.release_id == release_id,
            ReleaseApproval.user_id == member.user_id,
        )
    )
    existing_approval = existing.scalar_one_or_none()

    if existing_approval:
        existing_approval.approved = request.approved
        existing_approval.comment = request.comment
    else:
        approval = ReleaseApproval(
            release_id=release_id,
            user_id=member.user_id,
            approved=request.approved,
            comment=request.comment,
        )
        db.add(approval)

    # Update release status
    if request.approved:
        # Count approvals
        approvals_result = await db.execute(
            select(func.count(ReleaseApproval.id)).where(
                ReleaseApproval.release_id == release_id,
                ReleaseApproval.approved == True,
            )
        )
        approval_count = approvals_result.scalar() or 0

        if approval_count >= release.required_approvals:
            release.status = ReleaseStatus.APPROVED
            release.approved_by = release.approved_by or []
            if isinstance(release.approved_by, list):
                release.approved_by.append(str(member.user_id))
    else:
        release.status = ReleaseStatus.REJECTED
        release.rejected_by_id = member.user_id
        release.rejection_reason = request.comment

    await db.commit()
    await db.refresh(release)

    # Return latest approval
    result = await db.execute(
        select(ReleaseApproval, User)
        .join(User, ReleaseApproval.user_id == User.id)
        .where(ReleaseApproval.release_id == release_id, ReleaseApproval.user_id == member.user_id)
    )
    approval, user = result.one()

    return ReleaseApprovalResponse(
        **ReleaseApprovalResponse.model_validate(approval).model_dump(),
        user_name=user.name,
        user_email=user.email,
    )


@router.get("/{release_id}/approvals", response_model=List[ReleaseApprovalResponse])
async def list_release_approvals(
    release_id: UUID,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """List approvals for a release."""
    release = await db.get(Release, release_id)
    if not release:
        raise HTTPException(status_code=404, detail="Release not found")

    # Check access
    if current_user.global_role != GlobalRole.ADMIN:
        member = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == release.project_id,
                ProjectMember.user_id == current_user.id,
            )
        )
        if not member.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="Not a member of this project")

    result = await db.execute(
        select(ReleaseApproval, User)
        .join(User, ReleaseApproval.user_id == User.id)
        .where(ReleaseApproval.release_id == release_id)
    )
    approvals = result.all()

    return [
        ReleaseApprovalResponse(
            **ReleaseApprovalResponse.model_validate(a).model_dump(),
            user_name=u.name,
            user_email=u.email,
        )
        for a, u in approvals
    ]


# Quality Gates
@router.post("/{release_id}/quality-gates", response_model=QualityGateResultResponse, status_code=status.HTTP_201_CREATED)
async def add_quality_gate_result(
    release_id: UUID,
    request: QualityGateResultCreate,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Add quality gate result for release."""
    release = await db.get(Release, release_id)
    if not release:
        raise HTTPException(status_code=404, detail="Release not found")

    qg = QualityGateResult(
        release_id=release_id,
        gate_name=request.gate_name,
        gate_type=request.gate_type,
        passed=request.passed,
        score=request.score,
        threshold=request.threshold,
        details=request.details,
        artifact_url=request.artifact_url,
    )
    db.add(qg)

    # Check if all required gates passed
    gates_result = await db.execute(
        select(QualityGateResult).where(QualityGateResult.release_id == release_id)
    )
    all_gates = gates_result.scalars().all()

    # Update release quality gate status
    required_gate_types = ["test", "security"]  # Configurable
    all_passed = all(
        g.passed for g in all_gates
        if g.gate_type in required_gate_types
    )
    release.quality_gate_passed = all_passed
    release.quality_gate_results = str([{
        "gate_name": g.gate_name,
        "gate_type": g.gate_type,
        "passed": g.passed,
        "score": g.score,
    } for g in all_gates])

    await db.commit()
    await db.refresh(qg)

    return QualityGateResultResponse.model_validate(qg)


@router.get("/{release_id}/quality-gates", response_model=List[QualityGateResultResponse])
async def list_quality_gate_results(
    release_id: UUID,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """List quality gate results for release."""
    release = await db.get(Release, release_id)
    if not release:
        raise HTTPException(status_code=404, detail="Release not found")

    # Check access
    if current_user.global_role != GlobalRole.ADMIN:
        member = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == release.project_id,
                ProjectMember.user_id == current_user.id,
            )
        )
        if not member.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="Not a member of this project")

    result = await db.execute(
        select(QualityGateResult).where(QualityGateResult.release_id == release_id)
        .order_by(QualityGateResult.created_at)
    )
    return [QualityGateResultResponse.model_validate(g) for g in result.scalars().all()]