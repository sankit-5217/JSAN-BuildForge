"""Secrets management API routes (OpenBao/Vault integration)."""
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
    require_project_developer,
    require_project_viewer,
)
from app.models import (
    Project,
    SecretReference,
    SecretType,
    AuditLog,
    ProjectMember,
)
from app.schemas import (
    SecretReferenceCreate,
    SecretReferenceUpdate,
    SecretReferenceResponse,
    SecretReferenceTest,
    SecretReferenceTestResponse,
    SecretSyncRequest,
    SecretSyncResponse,
)
from app.services.openbao import openbao_service
from app.tasks.scheduled_tasks import sync_project_secrets_task

router = APIRouter()


@router.post("/projects/{project_id}/secrets", response_model=SecretReferenceResponse, status_code=status.HTTP_201_CREATED)
async def create_secret(
    project_id: UUID,
    request: SecretReferenceCreate,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Create a new secret reference (stores reference to OpenBao, not the value)."""
    project = await get_project_or_404(project_id, db)

    # Check if secret name already exists
    existing = await db.execute(
        select(SecretReference).where(
            SecretReference.project_id == project.id,
            SecretReference.name == request.name,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Secret with this name already exists")

    # Verify secret exists in OpenBao if path provided
    if request.vault_path:
        try:
            secret_data = await openbao_service.read_secret(request.vault_path)
            if not secret_data:
                raise HTTPException(status_code=404, detail="Secret not found in Vault at specified path")
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to read from Vault: {str(e)}")

    secret = SecretReference(
        project_id=project.id,
        name=request.name,
        description=request.description,
        secret_type=request.secret_type,
        vault_path=request.vault_path,
        vault_key=request.vault_key,
        is_active=True,
        created_by_id=member.user_id,
    )
    db.add(secret)
    await db.commit()
    await db.refresh(secret)

    # Audit log
    audit = AuditLog(
        project_id=project.id,
        user_id=member.user_id,
        action="secret.create",
        resource_type="secret",
        resource_id=str(secret.id),
        details={"name": request.name, "vault_path": request.vault_path},
    )
    db.add(audit)
    await db.commit()

    return SecretReferenceResponse.model_validate(secret)


@router.get("/projects/{project_id}/secrets", response_model=List[SecretReferenceResponse])
async def list_secrets(
    project_id: UUID,
    secret_type: Optional[str] = Query(None),
    include_values: bool = Query(False),
    member: ProjectMember = Depends(require_project_viewer),
    db: AsyncSession = Depends(get_db),
):
    """List secrets for a project."""
    project = await get_project_or_404(project_id, db)

    query = select(SecretReference).where(SecretReference.project_id == project.id)

    if secret_type:
        query = query.where(SecretReference.secret_type == secret_type)

    query = query.order_by(SecretReference.name)
    result = await db.execute(query)
    secrets = result.scalars().all()

    # Fetch values from OpenBao if requested (admin/developer only)
    secret_responses = []
    for secret in secrets:
        value = None
        if include_values and member.role.value in ("OWNER", "ADMIN", "DEVELOPER") and secret.vault_path:
            try:
                secret_data = await openbao_service.read_secret(secret.vault_path)
                if secret_data and secret.vault_key in secret_data:
                    value = secret_data[secret.vault_key]
            except Exception:
                pass

        secret_responses.append(SecretReferenceResponse(
            **SecretReferenceResponse.model_validate(secret).model_dump(),
            value=value if include_values else None,
        ))

    return secret_responses


@router.get("/projects/{project_id}/secrets/{secret_id}", response_model=SecretReferenceResponse)
async def get_secret(
    project_id: UUID,
    secret_id: UUID,
    include_value: bool = Query(False),
    member: ProjectMember = Depends(require_project_viewer),
    db: AsyncSession = Depends(get_db),
):
    """Get a secret by ID."""
    project = await get_project_or_404(project_id, db)

    secret = await db.get(SecretReference, secret_id)
    if not secret or secret.project_id != project.id:
        raise HTTPException(status_code=404, detail="Secret not found")

    value = None
    if include_value and member.role.value in ("OWNER", "ADMIN", "DEVELOPER") and secret.vault_path:
        try:
            secret_data = await openbao_service.read_secret(secret.vault_path)
            if secret_data and secret.vault_key in secret_data:
                value = secret_data[secret.vault_key]
        except Exception:
            pass

    return SecretReferenceResponse(
        **SecretReferenceResponse.model_validate(secret).model_dump(),
        value=value if include_value else None,
    )


@router.put("/projects/{project_id}/secrets/{secret_id}", response_model=SecretReferenceResponse)
async def update_secret(
    project_id: UUID,
    secret_id: UUID,
    request: SecretReferenceUpdate,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Update secret metadata (not the value - that's in Vault)."""
    project = await get_project_or_404(project_id, db)

    secret = await db.get(SecretReference, secret_id)
    if not secret or secret.project_id != project.id:
        raise HTTPException(status_code=404, detail="Secret not found")

    # Verify new vault path if provided
    if request.vault_path:
        try:
            secret_data = await openbao_service.read_secret(request.vault_path)
            if not secret_data:
                raise HTTPException(status_code=404, detail="Secret not found in Vault at specified path")
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to read from Vault: {str(e)}")

    if request.name is not None:
        secret.name = request.name
    if request.description is not None:
        secret.description = request.description
    if request.vault_path is not None:
        secret.vault_path = request.vault_path
    if request.vault_key is not None:
        secret.vault_key = request.vault_key
    if request.is_active is not None:
        secret.is_active = request.is_active

    secret.updated_at = func.now()
    await db.commit()
    await db.refresh(secret)

    # Audit log
    audit = AuditLog(
        project_id=project.id,
        user_id=member.user_id,
        action="secret.update",
        resource_type="secret",
        resource_id=str(secret.id),
        details={"name": request.name, "vault_path": request.vault_path},
    )
    db.add(audit)
    await db.commit()

    return SecretReferenceResponse.model_validate(secret)


@router.delete("/projects/{project_id}/secrets/{secret_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_secret(
    project_id: UUID,
    secret_id: UUID,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Delete a secret reference."""
    project = await get_project_or_404(project_id, db)

    secret = await db.get(SecretReference, secret_id)
    if not secret or secret.project_id != project.id:
        raise HTTPException(status_code=404, detail="Secret not found")

    await db.delete(secret)
    await db.commit()

    # Audit log
    audit = AuditLog(
        project_id=project.id,
        user_id=member.user_id,
        action="secret.delete",
        resource_type="secret",
        resource_id=str(secret_id),
        details={},
    )
    db.add(audit)
    await db.commit()


@router.post("/projects/{project_id}/secrets/test", response_model=SecretReferenceTestResponse)
async def test_secret(
    project_id: UUID,
    request: SecretReferenceTest,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Test if a secret can be resolved from OpenBao."""
    project = await get_project_or_404(project_id, db)

    try:
        secret_data = await openbao_service.read_secret(request.vault_path)
        if secret_data and request.vault_key in secret_data:
            value = secret_data[request.vault_key]
            # Return preview (first 4 and last 4 chars)
            preview = f"{value[:4]}...{value[-4:]}" if len(value) > 8 else "****"
            return SecretReferenceTestResponse(success=True, value_preview=preview)
        else:
            return SecretReferenceTestResponse(success=False, error="Key not found in secret data")
    except Exception as e:
        return SecretReferenceTestResponse(success=False, error=str(e))


@router.post("/projects/{project_id}/secrets/sync", response_model=SecretSyncResponse)
async def sync_secret(
    project_id: UUID,
    request: SecretSyncRequest,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Trigger sync of a secret from OpenBao (updates last_synced_at)."""
    project = await get_project_or_404(project_id, db)

    secret = await db.get(SecretReference, request.secret_ref_id)
    if not secret or secret.project_id != project.id:
        raise HTTPException(status_code=404, detail="Secret not found")

    # Run sync task
    task = sync_project_secrets_task.delay(str(project.id), str(secret.id))

    return SecretSyncResponse(
        success=True,
        last_synced_at=None,  # Will be updated by task
    )


@router.post("/projects/{project_id}/secrets/sync-all", response_model=SecretSyncResponse)
async def sync_all_secrets(
    project_id: UUID,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Trigger sync of all secrets for a project."""
    project = await get_project_or_404(project_id, db)

    task = sync_project_secrets_task.delay(str(project.id))

    return SecretSyncResponse(
        success=True,
        last_synced_at=None,
    )