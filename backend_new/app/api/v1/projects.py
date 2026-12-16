"""Project API routes."""
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.api.deps import (
    get_current_user,
    require_admin,
    require_auth,
    get_project_or_404,
    require_project_admin,
    require_project_developer,
    require_project_viewer,
)
from app.models import (
    Project,
    ProjectMember,
    ProjectRole,
    ProjectTemplate,
    BuildTemplate,
    User,
    GlobalRole,
)
from app.schemas import (
    ProjectCreate,
    ProjectUpdate,
    ProjectResponse,
    ProjectListResponse,
    ProjectMemberCreate,
    ProjectMemberUpdate,
    ProjectMemberResponse,
    ProjectTemplateCreate,
    ProjectTemplateResponse,
    BuildTemplateCreate,
    BuildTemplateUpdate,
    BuildTemplateResponse,
)

router = APIRouter()


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    request: ProjectCreate,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Create a new project."""
    # Check if slug is taken
    result = await db.execute(select(Project).where(Project.slug == request.slug))
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Project slug already exists")

    project = Project(
        name=request.name,
        slug=request.slug,
        description=request.description,
        repository_url=str(request.repository.url) if request.repository and request.repository.url else None,
        repository_provider=request.repository.provider if request.repository else None,
        repository_branch=request.repository.branch if request.repository else "main",
        repository_auth_type=request.repository.auth_type if request.repository else None,
        repository_credentials_ref=request.repository.credentials_ref if request.repository else None,
        build_command=request.build_config.build_command if request.build_config else None,
        build_env_vars=request.build_config.env_vars if request.build_config else None,
        framework=request.build_config.framework if request.build_config else None,
        android_keystore_ref=request.build_config.android_keystore_ref if request.build_config else None,
        ios_cert_ref=request.build_config.ios_cert_ref if request.build_config else None,
        notify_on_build_failure=request.notification_config.notify_on_build_failure if request.notification_config else True,
        notify_on_build_success=request.notification_config.notify_on_build_success if request.notification_config else False,
        slack_webhook_url=str(request.notification_config.slack_webhook_url) if request.notification_config and request.notification_config.slack_webhook_url else None,
        teams_webhook_url=str(request.notification_config.teams_webhook_url) if request.notification_config and request.notification_config.teams_webhook_url else None,
        artifact_retention_days=request.artifact_retention_days,
        max_artifacts_per_build=request.max_artifacts_per_build,
    )
    db.add(project)
    await db.flush()

    # Add creator as OWNER
    member = ProjectMember(
        user_id=current_user.id,
        project_id=project.id,
        role=ProjectRole.OWNER,
    )
    db.add(member)
    await db.commit()
    await db.refresh(project)

    return ProjectResponse.model_validate(project)


@router.get("", response_model=ProjectListResponse)
async def list_projects(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    search: Optional[str] = None,
    is_active: Optional[bool] = None,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """List projects accessible to current user."""
    # Admin sees all projects
    if current_user.global_role == GlobalRole.ADMIN:
        query = select(Project)
        count_query = select(func.count(Project.id))
    else:
        # Regular users see projects they're members of
        subquery = select(ProjectMember.project_id).where(ProjectMember.user_id == current_user.id)
        query = select(Project).where(Project.id.in_(subquery))
        count_query = select(func.count(Project.id)).where(Project.id.in_(subquery))

    if search:
        search_term = f"%{search}%"
        query = query.where(
            (Project.name.ilike(search_term)) | (Project.slug.ilike(search_term))
        )
        count_query = count_query.where(
            (Project.name.ilike(search_term)) | (Project.slug.ilike(search_term))
        )

    if is_active is not None:
        query = query.where(Project.is_active == is_active)
        count_query = count_query.where(Project.is_active == is_active)

    query = query.order_by(Project.created_at.desc()).limit(limit).offset(offset)

    result = await db.execute(query)
    projects = result.scalars().all()

    count_result = await db.execute(count_query)
    total = count_result.scalar()

    # Add member counts and user roles
    project_responses = []
    for project in projects:
        # Get member count
        member_count_result = await db.execute(
            select(func.count(ProjectMember.id)).where(ProjectMember.project_id == project.id)
        )
        member_count = member_count_result.scalar() or 0

        # Get build count
        from app.models.build import Build
        build_count_result = await db.execute(
            select(func.count(Build.id)).where(Build.project_id == project.id)
        )
        build_count = build_count_result.scalar() or 0

        # Get last build
        last_build_result = await db.execute(
            select(Build.finished_at).where(Build.project_id == project.id).order_by(Build.finished_at.desc()).limit(1)
        )
        last_build_at = last_build_result.scalar()

        # Get user's role in this project
        member_result = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == project.id,
                ProjectMember.user_id == current_user.id,
            )
        )
        member = member_result.scalar_one_or_none()
        user_role = member.role.value if member else None

        project_responses.append(ProjectResponse(
            **ProjectResponse.model_validate(project).model_dump(),
            user_role=user_role,
            member_count=member_count,
            build_count=build_count,
            last_build_at=last_build_at,
        ))

    return ProjectListResponse(
        projects=project_responses,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: UUID,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get project by ID."""
    project = await get_project_or_404(project_id, db)

    # Check access
    if current_user.global_role != GlobalRole.ADMIN:
        member_result = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == project_id,
                ProjectMember.user_id == current_user.id,
            )
        )
        if not member_result.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="Not a member of this project")

    # Add stats
    member_count_result = await db.execute(
        select(func.count(ProjectMember.id)).where(ProjectMember.project_id == project.id)
    )
    member_count = member_count_result.scalar() or 0

    from app.models.build import Build
    build_count_result = await db.execute(
        select(func.count(Build.id)).where(Build.project_id == project.id)
    )
    build_count = build_count_result.scalar() or 0

    last_build_result = await db.execute(
        select(Build.finished_at).where(Build.project_id == project.id).order_by(Build.finished_at.desc()).limit(1)
    )
    last_build_at = last_build_result.scalar()

    member_result = await db.execute(
        select(ProjectMember).where(
            ProjectMember.project_id == project.id,
            ProjectMember.user_id == current_user.id,
        )
    )
    member = member_result.scalar_one_or_none()
    user_role = member.role.value if member else None

    return ProjectResponse(
        **ProjectResponse.model_validate(project).model_dump(),
        user_role=user_role,
        member_count=member_count,
        build_count=build_count,
        last_build_at=last_build_at,
    )


@router.put("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: UUID,
    request: ProjectUpdate,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Update project (project admin+)."""
    project = await get_project_or_404(project_id, db)

    if request.name is not None:
        project.name = request.name
    if request.description is not None:
        project.description = request.description
    if request.is_active is not None:
        project.is_active = request.is_active
    if request.artifact_retention_days is not None:
        project.artifact_retention_days = request.artifact_retention_days
    if request.max_artifacts_per_build is not None:
        project.max_artifacts_per_build = request.max_artifacts_per_build

    if request.repository:
        project.repository_url = str(request.repository.url) if request.repository.url else None
        project.repository_provider = request.repository.provider
        project.repository_branch = request.repository.branch
        project.repository_auth_type = request.repository.auth_type
        project.repository_credentials_ref = request.repository.credentials_ref

    if request.build_config:
        project.build_command = request.build_config.build_command
        project.build_env_vars = request.build_config.env_vars
        project.framework = request.build_config.framework
        project.android_keystore_ref = request.build_config.android_keystore_ref
        project.ios_cert_ref = request.build_config.ios_cert_ref

    if request.notification_config:
        project.notify_on_build_failure = request.notification_config.notify_on_build_failure
        project.notify_on_build_success = request.notification_config.notify_on_build_success
        project.slack_webhook_url = str(request.notification_config.slack_webhook_url) if request.notification_config.slack_webhook_url else None
        project.teams_webhook_url = str(request.notification_config.teams_webhook_url) if request.notification_config.teams_webhook_url else None

    await db.commit()
    await db.refresh(project)

    return ProjectResponse.model_validate(project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: UUID,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Delete project (global admin only)."""
    project = await get_project_or_404(project_id, db)
    await db.delete(project)
    await db.commit()


# Project Members
@router.get("/{project_id}/members", response_model=List[ProjectMemberResponse])
async def list_project_members(
    project_id: UUID,
    member: ProjectMember = Depends(require_project_viewer),
    db: AsyncSession = Depends(get_db),
):
    """List project members."""
    result = await db.execute(
        select(ProjectMember, User)
        .join(User, ProjectMember.user_id == User.id)
        .where(ProjectMember.project_id == project_id)
        .order_by(ProjectMember.joined_at)
    )
    members = result.all()

    return [
        ProjectMemberResponse(
            id=m.ProjectMember.id,
            user_id=m.ProjectMember.user_id,
            project_id=m.ProjectMember.project_id,
            role=m.ProjectMember.role.value,
            joined_at=m.ProjectMember.joined_at,
            user_email=m.User.email,
            user_name=m.User.name,
            user_avatar_url=m.User.avatar_url,
            user_global_role=m.User.global_role.value,
        )
        for m in members
    ]


@router.post("/{project_id}/members", response_model=ProjectMemberResponse, status_code=status.HTTP_201_CREATED)
async def add_project_member(
    project_id: UUID,
    request: ProjectMemberCreate,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Add member to project."""
    project = await get_project_or_404(project_id, db)

    # Check if user exists
    user_result = await db.execute(select(User).where(User.id == request.user_id))
    user = user_result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Check if already a member
    existing = await db.execute(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == request.user_id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="User is already a member")

    new_member = ProjectMember(
        project_id=project_id,
        user_id=request.user_id,
        role=ProjectRole(request.role),
    )
    db.add(new_member)
    await db.commit()
    await db.refresh(new_member)

    return ProjectMemberResponse(
        **ProjectMemberResponse.model_validate(new_member).model_dump(),
        user_email=user.email,
        user_name=user.name,
        user_avatar_url=user.avatar_url,
        user_global_role=user.global_role.value,
    )


@router.put("/{project_id}/members/{user_id}", response_model=ProjectMemberResponse)
async def update_project_member(
    project_id: UUID,
    user_id: UUID,
    request: ProjectMemberUpdate,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Update project member role."""
    if member.user_id == user_id and member.role == ProjectRole.OWNER:
        raise HTTPException(status_code=400, detail="Cannot change your own owner role")

    target_member = await db.execute(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user_id,
        )
    )
    target_member = target_member.scalar_one_or_none()
    if not target_member:
        raise HTTPException(status_code=404, detail="Member not found")

    target_member.role = ProjectRole(request.role)
    await db.commit()
    await db.refresh(target_member)

    # Get user info
    user = await db.get(User, user_id)

    return ProjectMemberResponse(
        **ProjectMemberResponse.model_validate(target_member).model_dump(),
        user_email=user.email if user else None,
        user_name=user.name if user else None,
        user_avatar_url=user.avatar_url if user else None,
        user_global_role=user.global_role.value if user else None,
    )


@router.delete("/{project_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_project_member(
    project_id: UUID,
    user_id: UUID,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Remove member from project."""
    if member.user_id == user_id and member.role == ProjectRole.OWNER:
        raise HTTPException(status_code=400, detail="Cannot remove yourself as owner")

    target_member = await db.execute(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user_id,
        )
    )
    target_member = target_member.scalar_one_or_none()
    if not target_member:
        raise HTTPException(status_code=404, detail="Member not found")

    await db.delete(target_member)
    await db.commit()


# Project Templates
@router.get("/templates", response_model=List[ProjectTemplateResponse])
async def list_project_templates(
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """List project templates."""
    result = await db.execute(
        select(ProjectTemplate).where(
            (ProjectTemplate.is_public == True) | (ProjectTemplate.created_by_id == current_user.id)
        ).order_by(ProjectTemplate.created_at.desc())
    )
    templates = result.scalars().all()
    return [ProjectTemplateResponse.model_validate(t) for t in templates]


@router.post("/templates", response_model=ProjectTemplateResponse, status_code=status.HTTP_201_CREATED)
async def create_project_template(
    request: ProjectTemplateCreate,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Create project template."""
    template = ProjectTemplate(
        name=request.name,
        description=request.description,
        framework=request.framework,
        build_command=request.build_command,
        build_env_vars=request.build_env_vars,
        is_public=request.is_public,
        created_by_id=current_user.id,
    )
    db.add(template)
    await db.commit()
    await db.refresh(template)
    return ProjectTemplateResponse.model_validate(template)


# Build Templates
@router.get("/{project_id}/build-templates", response_model=List[BuildTemplateResponse])
async def list_build_templates(
    project_id: UUID,
    member: ProjectMember = Depends(require_project_viewer),
    db: AsyncSession = Depends(get_db),
):
    """List build templates for a project."""
    result = await db.execute(
        select(BuildTemplate).where(BuildTemplate.project_id == project_id).order_by(BuildTemplate.created_at.desc())
    )
    return [BuildTemplateResponse.model_validate(t) for t in result.scalars().all()]


@router.post("/{project_id}/build-templates", response_model=BuildTemplateResponse, status_code=status.HTTP_201_CREATED)
async def create_build_template(
    project_id: UUID,
    request: BuildTemplateCreate,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Create build template for project."""
    template = BuildTemplate(
        project_id=project_id,
        name=request.name,
        description=request.description,
        environment=request.environment,
        build_command=request.build_command,
        build_env_vars=request.build_env_vars,
        artifact_patterns=request.artifact_patterns,
        is_default=request.is_default,
    )
    db.add(template)
    await db.commit()
    await db.refresh(template)
    return BuildTemplateResponse.model_validate(template)


@router.put("/{project_id}/build-templates/{template_id}", response_model=BuildTemplateResponse)
async def update_build_template(
    project_id: UUID,
    template_id: UUID,
    request: BuildTemplateUpdate,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Update build template."""
    result = await db.execute(
        select(BuildTemplate).where(
            BuildTemplate.id == template_id,
            BuildTemplate.project_id == project_id,
        )
    )
    template = result.scalar_one_or_none()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")

    if request.name is not None:
        template.name = request.name
    if request.description is not None:
        template.description = request.description
    if request.environment is not None:
        template.environment = request.environment
    if request.build_command is not None:
        template.build_command = request.build_command
    if request.build_env_vars is not None:
        template.build_env_vars = request.build_env_vars
    if request.artifact_patterns is not None:
        template.artifact_patterns = request.artifact_patterns
    if request.is_default is not None:
        template.is_default = request.is_default

    await db.commit()
    await db.refresh(template)
    return BuildTemplateResponse.model_validate(template)


@router.delete("/{project_id}/build-templates/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_build_template(
    project_id: UUID,
    template_id: UUID,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Delete build template."""
    result = await db.execute(
        select(BuildTemplate).where(
            BuildTemplate.id == template_id,
            BuildTemplate.project_id == project_id,
        )
    )
    template = result.scalar_one_or_none()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")

    await db.delete(template)
    await db.commit()