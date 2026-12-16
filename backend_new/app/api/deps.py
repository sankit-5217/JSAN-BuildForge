"""API dependencies for authentication and authorization."""
from typing import Optional
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.security import decode_token
from app.models import User, GlobalRole, ProjectMember, ProjectRole

security = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Get current authenticated user from JWT token."""
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_token(credentials.credentials)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
            headers={"WWW-Authenticate": "Bearer"},
        )

    if payload.type != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
            headers={"WWW-Authenticate": "Bearer"},
        )

    result = await db.execute(select(User).where(User.id == payload.sub))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is disabled",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Attach token payload to request state for later use
    return user


async def get_current_user_optional(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> Optional[User]:
    """Get current user if authenticated, otherwise None."""
    if not credentials:
        return None

    try:
        payload = decode_token(credentials.credentials)
        if payload.type != "access":
            return None
    except ValueError:
        return None

    result = await db.execute(select(User).where(User.id == payload.sub))
    user = result.scalar_one_or_none()

    if not user or not user.is_active:
        return None

    return user


def require_auth(user: User = Depends(get_current_user)) -> User:
    """Require authentication (any role)."""
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    """Require ADMIN global role."""
    if user.global_role != GlobalRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return user


def require_developer(user: User = Depends(get_current_user)) -> User:
    """Require DEVELOPER or ADMIN global role."""
    if user.global_role not in (GlobalRole.ADMIN, GlobalRole.DEVELOPER):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Developer access required",
        )
    return user


async def get_project_member(
    project_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectMember:
    """Get project membership for current user."""
    result = await db.execute(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user.id,
        )
    )
    member = result.scalar_one_or_none()

    if not member:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not a member of this project",
        )

    return member


def require_project_role(*allowed_roles: ProjectRole):
    """Require specific project role(s)."""
    async def _check_role(
        member: ProjectMember = Depends(get_project_member),
    ) -> ProjectMember:
        if member.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Required role: {', '.join(r.value for r in allowed_roles)}",
            )
        return member
    return _check_role


# Convenience dependencies
require_project_owner = require_project_role(ProjectRole.OWNER)
require_project_admin = require_project_role(ProjectRole.OWNER, ProjectRole.ADMIN)
require_project_developer = require_project_role(ProjectRole.OWNER, ProjectRole.ADMIN, ProjectRole.DEVELOPER)
require_project_viewer = require_project_role(ProjectRole.OWNER, ProjectRole.ADMIN, ProjectRole.DEVELOPER, ProjectRole.VIEWER)


async def get_project_or_404(
    project_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> "Project":
    """Get project by ID or raise 404."""
    from app.models import Project
    result = await db.execute(select(Project).where(Project.id == project_id))
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project