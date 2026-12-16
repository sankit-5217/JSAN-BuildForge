"""Authentication API routes."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    create_token_pair,
    decode_token,
    generate_api_key,
    get_api_key_prefix,
    hash_password,
    validate_entra_token,
    verify_password,
)
from app.models import User, GlobalRole, ProjectMember, ProjectRole, ApiKey, AuditLog
from app.schemas import (
    EntraTokenRequest,
    EntraTokenResponse,
    DemoLoginRequest,
    TokenRefreshRequest,
    TokenResponse,
    UserResponse,
    UserUpdate,
    UserListResponse,
    UserRoleUpdate,
    UserWithStats,
    ApiKeyCreate,
    ApiKeyResponse,
    ApiKeyListResponse,
    CurrentUserResponse,
)
from app.api.deps import get_current_user, require_admin, require_auth

router = APIRouter()


# Demo users for development
DEMO_USERS = {
    "demo_token_dev1": {"email": "dev1@buildforge.local", "name": "Dev One", "role": GlobalRole.ADMIN},
    "demo_token_dev2": {"email": "dev2@buildforge.local", "name": "Dev Two", "role": GlobalRole.DEVELOPER},
    "demo_token_viewer": {"email": "viewer@buildforge.local", "name": "Viewer", "role": GlobalRole.VIEWER},
}


async def _get_or_create_user(db: AsyncSession, email: str, name: str, role: GlobalRole, provider: str = "entra", provider_id: str = None) -> User:
    """Get existing user or create new one."""
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()

    if not user:
        user = User(
            email=email,
            name=name,
            provider=provider,
            provider_id=provider_id or email,
            global_role=role,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)

    return user


async def _get_user_project_roles(db: AsyncSession, user_id: UUID) -> Dict[str, str]:
    """Get user's project roles."""
    result = await db.execute(
        select(ProjectMember).where(ProjectMember.user_id == user_id)
    )
    memberships = result.scalars().all()
    return {str(m.project_id): m.role.value for m in memberships}


@router.post("/entra", response_model=EntraTokenResponse)
async def entra_login(
    request: EntraTokenRequest,
    db: AsyncSession = Depends(get_db),
):
    """Exchange Entra ID token for JWT."""
    access_token = request.access_token

    # Check for demo tokens
    if access_token in DEMO_USERS:
        demo = DEMO_USERS[access_token]
        user = await _get_or_create_user(
            db, demo["email"], demo["name"], demo["role"], "demo", access_token
        )
    else:
        # Validate Entra token
        claims = await validate_entra_token(access_token)
        if not claims:
            raise HTTPException(status_code=401, detail="Invalid Entra token")

        user = await _get_or_create_user(
            db,
            claims.preferred_username or claims.email,
            claims.name or claims.given_name or "Entra User",
            GlobalRole.DEVELOPER,
            "entra",
            claims.oid,
        )

    # Update last login
    user.last_login_at = datetime.now(timezone.utc)
    await db.commit()

    # Get project roles
    project_roles = await _get_user_project_roles(db, user.id)

    # Create tokens
    tokens = create_token_pair(
        user_id=str(user.id),
        email=user.email,
        name=user.name or "",
        roles=[user.global_role.value],
        project_roles=project_roles,
    )

    # Audit log
    audit = AuditLog(
        user_id=user.id,
        action="login",
        entity="user",
        entity_id=str(user.id),
        metadata={"provider": user.provider},
    )
    db.add(audit)
    await db.commit()

    return EntraTokenResponse(
        token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        user=UserResponse.model_validate(user),
        project_roles=project_roles,
        is_new=False,
    )


@router.post("/demo", response_model=EntraTokenResponse)
async def demo_login(
    request: DemoLoginRequest,
    db: AsyncSession = Depends(get_db),
):
    """Login with demo token."""
    return await entra_login(EntraTokenRequest(access_token=request.demo_token), db)


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(
    request: TokenRefreshRequest,
    db: AsyncSession = Depends(get_db),
):
    """Refresh access token using refresh token."""
    try:
        payload = decode_token(request.refresh_token)
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))

    if payload.type != "refresh":
        raise HTTPException(status_code=401, detail="Invalid token type")

    # Get user
    result = await db.execute(select(User).where(User.id == payload.sub))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found or inactive")

    # Get project roles
    project_roles = await _get_user_project_roles(db, user.id)

    # Create new tokens
    tokens = create_token_pair(
        user_id=str(user.id),
        email=user.email,
        name=user.name or "",
        roles=[user.global_role.value],
        project_roles=project_roles,
    )

    return tokens


@router.get("/me", response_model=CurrentUserResponse)
async def get_current_user_info(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get current user profile with project roles."""
    project_roles = await _get_user_project_roles(db, current_user.id)
    user_data = UserResponse.model_validate(current_user)
    user_data.project_roles = project_roles
    return user_data


@router.put("/me", response_model=UserResponse)
async def update_current_user(
    request: dict = Body(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update current user profile."""
    # Parse request manually to avoid OpenAPI schema issues
    user_update = UserUpdate.model_validate(request)

    if user_update.name is not None:
        current_user.name = user_update.name
    if user_update.avatar_url is not None:
        current_user.avatar_url = user_update.avatar_url

    await db.commit()
    await db.refresh(current_user)
    return UserResponse.model_validate(current_user)


# Admin endpoints
@router.get("/users", response_model=UserListResponse)
async def list_users(
    limit: int = 50,
    offset: int = 0,
    search: Optional[str] = None,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all users (admin only)."""
    query = select(User)
    count_query = select(func.count(User.id))

    if search:
        search_term = f"%{search}%"
        query = query.where(
            (User.email.ilike(search_term)) | (User.name.ilike(search_term))
        )
        count_query = count_query.where(
            (User.email.ilike(search_term)) | (User.name.ilike(search_term))
        )

    query = query.order_by(User.created_at.desc()).limit(limit).offset(offset)

    result = await db.execute(query)
    users = result.scalars().all()

    count_result = await db.execute(count_query)
    total = count_result.scalar()

    # Add stats
    user_responses = []
    for user in users:
        # Get project and build counts
        projects_result = await db.execute(
            select(func.count(ProjectMember.id)).where(ProjectMember.user_id == user.id)
        )
        project_count = projects_result.scalar() or 0

        builds_result = await db.execute(
            select(func.count()).where(
                __import__("app.models.build", fromlist=["Build"]).Build.triggered_by_id == user.id
            )
        )
        build_count = builds_result.scalar() or 0

        user_responses.append(UserWithStats(
            **UserResponse.model_validate(user).model_dump(),
            project_count=project_count,
            build_count=build_count,
        ))

    return UserListResponse(
        users=user_responses,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.put("/users/{user_id}/role", response_model=UserResponse)
async def update_user_role(
    user_id: UUID,
    request: UserRoleUpdate,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Update user global role (admin only)."""
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot change your own role")

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.global_role = GlobalRole(request.role)
    await db.commit()
    await db.refresh(user)

    # Audit log
    audit = AuditLog(
        user_id=current_user.id,
        action="role_change",
        entity="user",
        entity_id=str(user_id),
        metadata={"new_role": request.role, "changed_by": str(current_user.id)},
    )
    db.add(audit)
    await db.commit()

    return UserResponse.model_validate(user)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: UUID,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Delete user (admin only)."""
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot delete yourself")

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    await db.delete(user)
    await db.commit()

    # Audit log
    audit = AuditLog(
        user_id=current_user.id,
        action="user_delete",
        entity="user",
        entity_id=str(user_id),
        metadata={"deleted_user_email": user.email},
    )
    db.add(audit)
    await db.commit()


# API Keys
@router.post("/api-keys", response_model=ApiKeyResponse, status_code=status.HTTP_201_CREATED)
async def create_api_key(
    request: ApiKeyCreate,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Create API key for current user."""
    full_key, key_hash = generate_api_key()
    prefix = get_api_key_prefix(full_key)

    api_key = ApiKey(
        user_id=current_user.id,
        name=request.name,
        key_hash=key_hash,
        prefix=prefix,
        expires_at=request.expires_at,
    )
    db.add(api_key)
    await db.commit()
    await db.refresh(api_key)

    # Audit log
    audit = AuditLog(
        user_id=current_user.id,
        action="api_key_create",
        entity="api_key",
        entity_id=str(api_key.id),
        metadata={"name": request.name},
    )
    db.add(audit)
    await db.commit()

    return ApiKeyResponse(
        id=api_key.id,
        name=api_key.name,
        prefix=api_key.prefix,
        key=full_key,  # Only returned once
        last_used_at=api_key.last_used_at,
        expires_at=api_key.expires_at,
        created_at=api_key.created_at,
    )


@router.get("/api-keys", response_model=ApiKeyListResponse)
async def list_api_keys(
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """List current user's API keys."""
    result = await db.execute(
        select(ApiKey).where(ApiKey.user_id == current_user.id).order_by(ApiKey.created_at.desc())
    )
    keys = result.scalars().all()

    return ApiKeyListResponse(
        keys=[ApiKeyResponse.model_validate(k) for k in keys]
    )


@router.delete("/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_api_key(
    key_id: UUID,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Delete API key."""
    result = await db.execute(
        select(ApiKey).where(ApiKey.id == key_id, ApiKey.user_id == current_user.id)
    )
    api_key = result.scalar_one_or_none()
    if not api_key:
        raise HTTPException(status_code=404, detail="API key not found")

    await db.delete(api_key)
    await db.commit()

    # Audit log
    audit = AuditLog(
        user_id=current_user.id,
        action="api_key_delete",
        entity="api_key",
        entity_id=str(key_id),
        metadata={"name": api_key.name},
    )
    db.add(audit)
    await db.commit()