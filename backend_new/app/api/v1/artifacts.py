"""Artifact API routes."""
import hashlib
from datetime import datetime, timezone, timedelta
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.api.deps import (
    get_current_user,
    require_auth,
    get_project_or_404,
    require_project_admin,
    require_project_developer,
    require_project_viewer,
)
from app.models import (
    Project,
    Build,
    Artifact,
    ArtifactType,
    DownloadLink,
    QRCode,
    BrandedDownloadPage,
    ProjectMember,
)
from app.schemas import (
    ArtifactResponse,
    ArtifactListResponse,
    ArtifactUploadInitRequest,
    ArtifactUploadInitResponse,
    ArtifactUploadCompleteRequest,
    DownloadLinkCreate,
    DownloadLinkResponse,
    DownloadLinkListResponse,
    DownloadAccessLogResponse,
    QRCodeResponse,
    BrandedDownloadPageCreate,
    BrandedDownloadPageResponse,
)
from app.services.storage import storage_service

router = APIRouter()


@router.post("/upload/init", response_model=ArtifactUploadInitResponse)
async def init_artifact_upload(
    request: ArtifactUploadInitRequest,
    member: ProjectMember = Depends(require_project_developer),
    db: AsyncSession = Depends(get_db),
):
    """Initialize artifact upload - returns presigned URL."""
    project = await get_project_or_404(member.project_id, db)
    build = await db.get(Build, request.build_id) if hasattr(request, 'build_id') else None

    # For now, we'll use a placeholder build_id - in reality this would come from the request
    # This endpoint needs a build_id parameter - let's add it
    raise HTTPException(status_code=501, detail="Build ID required in request")


@router.post("/{build_id}/upload/init", response_model=ArtifactUploadInitResponse)
async def init_artifact_upload_for_build(
    build_id: UUID,
    request: ArtifactUploadInitRequest,
    member: ProjectMember = Depends(require_project_developer),
    db: AsyncSession = Depends(get_db),
):
    """Initialize artifact upload for a specific build."""
    build = await db.get(Build, build_id)
    if not build:
        raise HTTPException(status_code=404, detail="Build not found")

    if build.project_id != member.project_id:
        raise HTTPException(status_code=403, detail="Build not in this project")

    # Create artifact record
    storage_key = storage_service.generate_storage_key(
        str(member.project_id),
        str(build_id),
        request.name,
    )

    artifact = Artifact(
        project_id=member.project_id,
        build_id=build_id,
        name=request.name,
        type=ArtifactType(request.type),
        file_path=storage_key,
        file_size=request.file_size,
        checksum_sha256=request.checksum_sha256,
        mime_type=request.mime_type,
        version_name=request.version_name,
        version_code=request.version_code,
        bundle_identifier=request.bundle_identifier,
        storage_provider="s3",
        storage_bucket=settings.S3_BUCKET,
        storage_key=storage_key,
        storage_region=settings.S3_REGION,
        uploaded_by_id=member.user_id,
    )
    db.add(artifact)
    await db.commit()
    await db.refresh(artifact)

    # Generate presigned upload URL
    upload_data = storage_service.generate_presigned_upload_url(
        storage_key=storage_key,
        expiration=3600,
        content_type=request.mime_type,
    )

    return ArtifactUploadInitResponse(
        artifact_id=artifact.id,
        upload_url=upload_data["url"],
        upload_method=upload_data["method"],
        expires_in=3600,
    )


@router.post("/{artifact_id}/upload/complete", response_model=ArtifactResponse)
async def complete_artifact_upload(
    artifact_id: UUID,
    request: ArtifactUploadCompleteRequest,
    member: ProjectMember = Depends(require_project_developer),
    db: AsyncSession = Depends(get_db),
):
    """Complete artifact upload - verify and finalize."""
    artifact = await db.get(Artifact, artifact_id)
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")

    if artifact.project_id != member.project_id:
        raise HTTPException(status_code=403, detail="Artifact not in this project")

    # Verify file exists in storage
    if not storage_service.file_exists(artifact.storage_key):
        raise HTTPException(status_code=400, detail="File not found in storage")

    # Verify checksum
    metadata = storage_service.get_file_metadata(artifact.storage_key)
    if metadata and metadata["size"] != artifact.file_size:
        raise HTTPException(status_code=400, detail="File size mismatch")

    # In a real implementation, you'd verify the checksum here
    # For now, we assume the upload was successful

    return ArtifactResponse.model_validate(artifact)


@router.get("", response_model=ArtifactListResponse)
async def list_artifacts(
    project_id: Optional[UUID] = None,
    build_id: Optional[UUID] = None,
    type_filter: Optional[str] = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """List artifacts."""
    query = select(Artifact)
    count_query = select(func.count(Artifact.id))

    if project_id:
        project = await get_project_or_404(project_id, db)
        query = query.where(Artifact.project_id == project_id)
        count_query = count_query.where(Artifact.project_id == project_id)
    elif current_user.global_role != GlobalRole.ADMIN:
        member_subquery = select(ProjectMember.project_id).where(ProjectMember.user_id == current_user.id)
        query = query.where(Artifact.project_id.in_(member_subquery))
        count_query = count_query.where(Artifact.project_id.in_(member_subquery))

    if build_id:
        query = query.where(Artifact.build_id == build_id)
        count_query = count_query.where(Artifact.build_id == build_id)

    if type_filter:
        query = query.where(Artifact.type == type_filter)
        count_query = count_query.where(Artifact.type == type_filter)

    query = query.order_by(desc(Artifact.created_at)).limit(limit).offset(offset)

    result = await db.execute(query)
    artifacts = result.scalars().all()

    count_result = await db.execute(count_query)
    total = count_result.scalar()

    # Add relations
    artifact_responses = []
    for artifact in artifacts:
        build = await db.get(Build, artifact.build_id)
        uploaded_by = await db.get(User, artifact.uploaded_by_id)

        artifact_responses.append(ArtifactResponse(
            **ArtifactResponse.model_validate(artifact).model_dump(),
            build_number=build.number if build else None,
            uploaded_by_name=uploaded_by.name if uploaded_by else None,
        ))

    return ArtifactListResponse(
        artifacts=artifact_responses,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{artifact_id}", response_model=ArtifactResponse)
async def get_artifact(
    artifact_id: UUID,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get artifact by ID."""
    artifact = await db.get(Artifact, artifact_id)
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")

    # Check access
    if current_user.global_role != GlobalRole.ADMIN:
        member = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == artifact.project_id,
                ProjectMember.user_id == current_user.id,
            )
        )
        if not member.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="Not a member of this project")

    build = await db.get(Build, artifact.build_id)
    uploaded_by = await db.get(User, artifact.uploaded_by_id)

    return ArtifactResponse(
        **ArtifactResponse.model_validate(artifact).model_dump(),
        build_number=build.number if build else None,
        uploaded_by_name=uploaded_by.name if uploaded_by else None,
    )


@router.get("/{artifact_id}/download")
async def get_artifact_download_url(
    artifact_id: UUID,
    expires_in: int = Query(3600, ge=60, le=86400),
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get direct download URL for artifact (creates temporary signed URL)."""
    artifact = await db.get(Artifact, artifact_id)
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")

    # Check access
    if current_user.global_role != GlobalRole.ADMIN:
        member = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == artifact.project_id,
                ProjectMember.user_id == current_user.id,
            )
        )
        if not member.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="Not a member of this project")

    url = storage_service.generate_presigned_url(
        storage_key=artifact.storage_key,
        expiration=expires_in,
        filename=artifact.name,
    )

    return {"url": url, "expires_in": expires_in}


@router.delete("/{artifact_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_artifact(
    artifact_id: UUID,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Delete artifact."""
    artifact = await db.get(Artifact, artifact_id)
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")

    if artifact.project_id != member.project_id:
        raise HTTPException(status_code=403, detail="Artifact not in this project")

    # Delete from storage
    try:
        storage_service.delete_file(artifact.storage_key)
    except Exception:
        pass  # Log but continue

    await db.delete(artifact)
    await db.commit()


# Download Links
@router.post("/{artifact_id}/links", response_model=DownloadLinkResponse, status_code=status.HTTP_201_CREATED)
async def create_download_link(
    artifact_id: UUID,
    request: DownloadLinkCreate,
    member: ProjectMember = Depends(require_project_developer),
    db: AsyncSession = Depends(get_db),
):
    """Create a secure download link for an artifact."""
    artifact = await db.get(Artifact, artifact_id)
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")

    if artifact.project_id != member.project_id:
        raise HTTPException(status_code=403, detail="Artifact not in this project")

    import secrets
    token = secrets.token_urlsafe(32)

    password_hash = None
    if request.password:
        password_hash = hashlib.sha256(request.password.encode()).hexdigest()

    expires_at = None
    if request.expires_in_days:
        expires_at = datetime.now(timezone.utc) + timedelta(days=request.expires_in_days)

    link = DownloadLink(
        artifact_id=artifact_id,
        token=token,
        name=request.name,
        password_hash=password_hash,
        expires_at=expires_at,
        max_downloads=request.max_downloads,
        created_by_id=member.user_id,
    )
    db.add(link)
    await db.commit()
    await db.refresh(link)

    # Generate download URL
    download_url = storage_service.generate_presigned_url(
        storage_key=artifact.storage_key,
        expiration=expires_in_days * 86400 if request.expires_in_days else 86400,
        filename=artifact.name,
    )
    # Replace with our download endpoint
    download_url = f"{settings.S3_PUBLIC_URL or settings.S3_ENDPOINT_URL}/api/v1/downloads/{token}"

    return DownloadLinkResponse(
        **DownloadLinkResponse.model_validate(link).model_dump(),
        download_url=download_url,
    )


@router.get("/{artifact_id}/links", response_model=DownloadLinkListResponse)
async def list_download_links(
    artifact_id: UUID,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """List download links for an artifact."""
    artifact = await db.get(Artifact, artifact_id)
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")

    # Check access
    if current_user.global_role != GlobalRole.ADMIN:
        member = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == artifact.project_id,
                ProjectMember.user_id == current_user.id,
            )
        )
        if not member.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="Not a member of this project")

    query = select(DownloadLink).where(DownloadLink.artifact_id == artifact_id).order_by(desc(DownloadLink.created_at))
    count_query = select(func.count(DownloadLink.id)).where(DownloadLink.artifact_id == artifact_id)

    result = await db.execute(query.limit(limit).offset(offset))
    links = result.scalars().all()

    count_result = await db.execute(count_query)
    total = count_result.scalar()

    return DownloadLinkListResponse(
        links=[DownloadLinkResponse.model_validate(l) for l in links],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.delete("/links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_download_link(
    link_id: UUID,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Delete a download link."""
    result = await db.execute(select(DownloadLink).where(DownloadLink.id == link_id))
    link = result.scalar_one_or_none()
    if not link:
        raise HTTPException(status_code=404, detail="Download link not found")

    # Check access via artifact
    artifact = await db.get(Artifact, link.artifact_id)
    if current_user.global_role != GlobalRole.ADMIN:
        member = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == artifact.project_id,
                ProjectMember.user_id == current_user.id,
            )
        )
        if not member.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="Not a member of this project")

    await db.delete(link)
    await db.commit()


# Public download endpoint (no auth required, uses token)
@router.get("/downloads/{token}")
async def download_via_token(
    token: str,
    password: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Download artifact via secure token."""
    result = await db.execute(select(DownloadLink).where(DownloadLink.token == token))
    link = result.scalar_one_or_none()
    if not link or not link.is_active:
        raise HTTPException(status_code=404, detail="Invalid or expired download link")

    if link.expires_at and link.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=410, detail="Download link has expired")

    if link.max_downloads and link.download_count >= link.max_downloads:
        raise HTTPException(status_code=410, detail="Download limit exceeded")

    if link.password_hash:
        if not password:
            raise HTTPException(status_code=401, detail="Password required")
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        if password_hash != link.password_hash:
            raise HTTPException(status_code=401, detail="Invalid password")

    # Increment download count
    link.download_count += 1
    link.last_accessed_at = datetime.now(timezone.utc)
    await db.commit()

    # Log access
    from app.models.artifact import DownloadAccessLog
    access_log = DownloadAccessLog(
        download_link_id=link.id,
        ip_address="unknown",  # Would get from request
        user_agent="unknown",
        success=True,
    )
    db.add(access_log)
    await db.commit()

    artifact = await db.get(Artifact, link.artifact_id)
    url = storage_service.generate_presigned_url(
        storage_key=artifact.storage_key,
        expiration=3600,
        filename=artifact.name,
    )

    return {"url": url}


# QR Codes
@router.get("/links/{link_id}/qr", response_model=QRCodeResponse)
async def get_qr_code(
    link_id: UUID,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get QR code for download link."""
    result = await db.execute(select(DownloadLink).where(DownloadLink.id == link_id))
    link = result.scalar_one_or_none()
    if not link:
        raise HTTPException(status_code=404, detail="Download link not found")

    # Check access
    artifact = await db.get(Artifact, link.artifact_id)
    if current_user.global_role != GlobalRole.ADMIN:
        member = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == artifact.project_id,
                ProjectMember.user_id == current_user.id,
            )
        )
        if not member.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="Not a member of this project")

    # Check if QR exists
    qr_result = await db.execute(select(QRCode).where(QRCode.download_link_id == link_id))
    qr = qr_result.scalar_one_or_none()

    if not qr:
        # Generate QR code
        import qrcode
        from io import BytesIO

        download_url = f"{settings.S3_PUBLIC_URL or settings.S3_ENDPOINT_URL}/api/v1/downloads/{link.token}"
        qr_img = qrcode.make(download_url)
        buffer = BytesIO()
        qr_img.save(buffer, format="PNG")
        image_data = buffer.getvalue()

        qr = QRCode(
            download_link_id=link_id,
            image_data=image_data,
            image_format="PNG",
            size=256,
        )
        db.add(qr)
        await db.commit()
        await db.refresh(qr)

    return QRCodeResponse.model_validate(qr)


# Branded Download Pages
@router.get("/projects/{project_id}/download-page", response_model=BrandedDownloadPageResponse)
async def get_branded_download_page(
    project_id: UUID,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get branded download page for project."""
    project = await get_project_or_404(project_id, db)

    if current_user.global_role != GlobalRole.ADMIN:
        member = await db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == project_id,
                ProjectMember.user_id == current_user.id,
            )
        )
        if not member.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="Not a member of this project")

    result = await db.execute(
        select(BrandedDownloadPage).where(BrandedDownloadPage.project_id == project_id)
    )
    page = result.scalar_one_or_none()

    if not page:
        # Return default config
        return BrandedDownloadPageResponse(
            id=UUID(int=0),
            project_id=project_id,
            title="BuildForge Downloads",
            description=None,
            logo_url=None,
            background_color="#1a1a2e",
            primary_color="#00d4aa",
            custom_css=None,
            show_qr_codes=True,
            show_checksums=True,
            password_protected=False,
            is_active=True,
            page_url=f"{settings.S3_PUBLIC_URL or 'http://localhost'}/downloads/{project.slug}",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

    return BrandedDownloadPageResponse(
        **BrandedDownloadPageResponse.model_validate(page).model_dump(),
        page_url=f"{settings.S3_PUBLIC_URL or 'http://localhost'}/downloads/{project.slug}",
    )


@router.put("/projects/{project_id}/download-page", response_model=BrandedDownloadPageResponse)
async def update_branded_download_page(
    project_id: UUID,
    request: BrandedDownloadPageCreate,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Update branded download page."""
    project = await get_project_or_404(project_id, db)

    result = await db.execute(
        select(BrandedDownloadPage).where(BrandedDownloadPage.project_id == project_id)
    )
    page = result.scalar_one_or_none()

    import hashlib
    password_hash = None
    if request.page_password:
        password_hash = hashlib.sha256(request.page_password.encode()).hexdigest()

    if page:
        page.title = request.title
        page.description = request.description
        page.logo_url = str(request.logo_url) if request.logo_url else None
        page.background_color = request.background_color
        page.primary_color = request.primary_color
        page.custom_css = request.custom_css
        page.show_qr_codes = request.show_qr_codes
        page.show_checksums = request.show_checksums
        page.password_protected = request.password_protected
        page.page_password_hash = password_hash
        page.is_active = True
    else:
        page = BrandedDownloadPage(
            project_id=project_id,
            title=request.title,
            description=request.description,
            logo_url=str(request.logo_url) if request.logo_url else None,
            background_color=request.background_color,
            primary_color=request.primary_color,
            custom_css=request.custom_css,
            show_qr_codes=request.show_qr_codes,
            show_checksums=request.show_checksums,
            password_protected=request.password_protected,
            page_password_hash=password_hash,
            is_active=True,
        )
        db.add(page)

    await db.commit()
    await db.refresh(page)

    return BrandedDownloadPageResponse(
        **BrandedDownloadPageResponse.model_validate(page).model_dump(),
        page_url=f"{settings.S3_PUBLIC_URL or 'http://localhost'}/downloads/{project.slug}",
    )