"""Webhook API routes."""
import hmac
import hashlib
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select, func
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
    Webhook,
    WebhookEvent,
    WebhookDelivery,
    AuditLog,
)
from app.schemas import (
    WebhookCreate,
    WebhookUpdate,
    WebhookResponse,
    WebhookListResponse,
    WebhookDeliveryResponse,
    WebhookDeliveryListResponse,
    WebhookTestRequest,
    WebhookTestResponse,
)
from app.tasks.webhook_tasks import deliver_webhook_task

router = APIRouter()


# Webhook secret verification
async def verify_webhook_signature(request: Request, webhook: Webhook) -> bool:
    """Verify webhook signature."""
    if not webhook.secret:
        return True

    body = await request.body()
    signature = request.headers.get("X-Webhook-Signature", "")
    expected = hmac.new(
        webhook.secret.encode(),
        body,
        hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(f"sha256={expected}", signature)


@router.post("/projects/{project_id}/webhooks", response_model=WebhookResponse, status_code=status.HTTP_201_CREATED)
async def create_webhook(
    project_id: UUID,
    request: WebhookCreate,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Create a new webhook."""
    project = await get_project_or_404(project_id, db)

    webhook = Webhook(
        project_id=project.id,
        name=request.name,
        url=request.url,
        secret=request.secret,
        events=request.events,
        is_active=request.is_active,
        headers=request.headers,
        timeout_seconds=request.timeout_seconds,
        max_retries=request.max_retries,
        created_by_id=member.user_id,
    )
    db.add(webhook)
    await db.commit()
    await db.refresh(webhook)

    # Audit log
    audit = AuditLog(
        project_id=project.id,
        user_id=member.user_id,
        action="webhook.create",
        resource_type="webhook",
        resource_id=str(webhook.id),
        details={"name": request.name, "url": request.url, "events": [e.value for e in request.events]},
    )
    db.add(audit)
    await db.commit()

    return WebhookResponse.model_validate(webhook)


@router.get("/projects/{project_id}/webhooks", response_model=WebhookListResponse)
async def list_webhooks(
    project_id: UUID,
    is_active: Optional[bool] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    member: ProjectMember = Depends(require_project_viewer),
    db: AsyncSession = Depends(get_db),
):
    """List webhooks for a project."""
    project = await get_project_or_404(project_id, db)

    query = select(Webhook).where(Webhook.project_id == project.id)

    if is_active is not None:
        query = query.where(Webhook.is_active == is_active)

    query = query.order_by(desc(Webhook.created_at)).limit(limit).offset(offset)

    result = await db.execute(query)
    webhooks = result.scalars().all()

    count_result = await db.execute(
        select(func.count(Webhook.id)).where(Webhook.project_id == project.id)
    )
    total = count_result.scalar()

    return WebhookListResponse(
        webhooks=[WebhookResponse.model_validate(w) for w in webhooks],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/projects/{project_id}/webhooks/{webhook_id}", response_model=WebhookResponse)
async def get_webhook(
    project_id: UUID,
    webhook_id: UUID,
    member: ProjectMember = Depends(require_project_viewer),
    db: AsyncSession = Depends(get_db),
):
    """Get webhook by ID."""
    project = await get_project_or_404(project_id, db)

    webhook = await db.get(Webhook, webhook_id)
    if not webhook or webhook.project_id != project.id:
        raise HTTPException(status_code=404, detail="Webhook not found")

    return WebhookResponse.model_validate(webhook)


@router.put("/projects/{project_id}/webhooks/{webhook_id}", response_model=WebhookResponse)
async def update_webhook(
    project_id: UUID,
    webhook_id: UUID,
    request: WebhookUpdate,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Update webhook."""
    project = await get_project_or_404(project_id, db)

    webhook = await db.get(Webhook, webhook_id)
    if not webhook or webhook.project_id != project.id:
        raise HTTPException(status_code=404, detail="Webhook not found")

    if request.name is not None:
        webhook.name = request.name
    if request.url is not None:
        webhook.url = request.url
    if request.secret is not None:
        webhook.secret = request.secret
    if request.events is not None:
        webhook.events = request.events
    if request.is_active is not None:
        webhook.is_active = request.is_active
    if request.headers is not None:
        webhook.headers = request.headers
    if request.timeout_seconds is not None:
        webhook.timeout_seconds = request.timeout_seconds
    if request.max_retries is not None:
        webhook.max_retries = request.max_retries

    await db.commit()
    await db.refresh(webhook)

    # Audit log
    audit = AuditLog(
        project_id=project.id,
        user_id=member.user_id,
        action="webhook.update",
        resource_type="webhook",
        resource_id=str(webhook.id),
        details={"name": webhook.name},
    )
    db.add(audit)
    await db.commit()

    return WebhookResponse.model_validate(webhook)


@router.delete("/projects/{project_id}/webhooks/{webhook_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_webhook(
    project_id: UUID,
    webhook_id: UUID,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Delete webhook."""
    project = await get_project_or_404(project_id, db)

    webhook = await db.get(Webhook, webhook_id)
    if not webhook or webhook.project_id != project.id:
        raise HTTPException(status_code=404, detail="Webhook not found")

    # Audit log
    audit = AuditLog(
        project_id=project.id,
        user_id=member.user_id,
        action="webhook.delete",
        resource_type="webhook",
        resource_id=str(webhook.id),
        details={"name": webhook.name},
    )
    db.add(audit)

    await db.delete(webhook)
    await db.commit()


@router.post("/projects/{project_id}/webhooks/{webhook_id}/test", response_model=WebhookTestResponse)
async def test_webhook(
    project_id: UUID,
    webhook_id: UUID,
    request: WebhookTestRequest,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Test webhook delivery."""
    project = await get_project_or_404(project_id, db)

    webhook = await db.get(Webhook, webhook_id)
    if not webhook or webhook.project_id != project.id:
        raise HTTPException(status_code=404, detail="Webhook not found")

    # Create test payload
    test_payload = {
        "event": "webhook.test",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "project": {
            "id": str(project.id),
            "name": project.name,
            "slug": project.slug,
        },
        "webhook": {
            "id": str(webhook.id),
            "name": webhook.name,
        },
        "data": request.test_data or {},
    }

    # Deliver test webhook
    task = deliver_webhook_task.delay(
        str(webhook.id),
        "webhook.test",
        test_payload,
        is_test=True,
    )

    return WebhookTestResponse(
        task_id=task.id,
        status="queued",
        message="Test webhook queued for delivery",
    )


@router.get("/projects/{project_id}/webhooks/{webhook_id}/deliveries", response_model=WebhookDeliveryListResponse)
async def list_webhook_deliveries(
    project_id: UUID,
    webhook_id: UUID,
    success: Optional[bool] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    member: ProjectMember = Depends(require_project_viewer),
    db: AsyncSession = Depends(get_db),
):
    """List webhook delivery history."""
    project = await get_project_or_404(project_id, db)

    webhook = await db.get(Webhook, webhook_id)
    if not webhook or webhook.project_id != project.id:
        raise HTTPException(status_code=404, detail="Webhook not found")

    query = select(WebhookDelivery).where(WebhookDelivery.webhook_id == webhook.id)

    if success is not None:
        query = query.where(WebhookDelivery.success == success)

    query = query.order_by(desc(WebhookDelivery.created_at)).limit(limit).offset(offset)

    result = await db.execute(query)
    deliveries = result.scalars().all()

    count_result = await db.execute(
        select(func.count(WebhookDelivery.id)).where(WebhookDelivery.webhook_id == webhook.id)
    )
    total = count_result.scalar()

    return WebhookDeliveryListResponse(
        deliveries=[WebhookDeliveryResponse.model_validate(d) for d in deliveries],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/projects/{project_id}/webhooks/{webhook_id}/deliveries/{delivery_id}", response_model=WebhookDeliveryResponse)
async def get_webhook_delivery(
    project_id: UUID,
    webhook_id: UUID,
    delivery_id: UUID,
    member: ProjectMember = Depends(require_project_viewer),
    db: AsyncSession = Depends(get_db),
):
    """Get webhook delivery details."""
    project = await get_project_or_404(project_id, db)

    webhook = await db.get(Webhook, webhook_id)
    if not webhook or webhook.project_id != project.id:
        raise HTTPException(status_code=404, detail="Webhook not found")

    delivery = await db.get(WebhookDelivery, delivery_id)
    if not delivery or delivery.webhook_id != webhook.id:
        raise HTTPException(status_code=404, detail="Delivery not found")

    return WebhookDeliveryResponse.model_validate(delivery)


@router.post("/projects/{project_id}/webhooks/{webhook_id}/deliveries/{delivery_id}/retry", status_code=status.HTTP_202_ACCEPTED)
async def retry_webhook_delivery(
    project_id: UUID,
    webhook_id: UUID,
    delivery_id: UUID,
    member: ProjectMember = Depends(require_project_admin),
    db: AsyncSession = Depends(get_db),
):
    """Retry failed webhook delivery."""
    project = await get_project_or_404(project_id, db)

    webhook = await db.get(Webhook, webhook_id)
    if not webhook or webhook.project_id != project.id:
        raise HTTPException(status_code=404, detail="Webhook not found")

    delivery = await db.get(WebhookDelivery, delivery_id)
    if not delivery or delivery.webhook_id != webhook.id:
        raise HTTPException(status_code=404, detail="Delivery not found")

    if delivery.success:
        raise HTTPException(status_code=400, detail="Delivery already succeeded")

    # Retry delivery
    task = deliver_webhook_task.delay(
        str(webhook.id),
        delivery.event,
        delivery.payload,
        retry_count=0,
    )

    return {"task_id": task.id, "status": "queued"}


# Incoming webhook endpoint (for external services like GitHub, GitLab, etc.)
@router.post("/incoming/{project_slug}/{webhook_token}")
async def receive_incoming_webhook(
    project_slug: str,
    webhook_token: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Receive incoming webhook from external service."""
    # Find webhook by token (would be a separate field on Webhook model)
    # For now, find by project slug and verify signature
    project_result = await db.execute(
        select(Project).where(Project.slug == project_slug)
    )
    project = project_result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Find active webhooks for this project that accept this event
    # In real implementation, would match by token
    webhooks_result = await db.execute(
        select(Webhook).where(
            Webhook.project_id == project.id,
            Webhook.is_active == True,
        )
    )
    webhooks = webhooks_result.scalars().all()

    if not webhooks:
        raise HTTPException(status_code=404, detail="No webhooks configured")

    body = await request.body()
    headers = dict(request.headers)

    # Determine event type from headers (GitHub: X-GitHub-Event, GitLab: X-Gitlab-Event, etc.)
    event_type = headers.get("X-GitHub-Event") or headers.get("X-Gitlab-Event") or "unknown"

    # For each matching webhook, queue delivery
    for webhook in webhooks:
        if event_type in [e.value for e in webhook.events] or "*" in [e.value for e in webhook.events]:
            # Verify signature if secret configured
            if webhook.secret:
                signature = headers.get("X-Hub-Signature-256") or headers.get("X-Webhook-Signature", "")
                expected = hmac.new(
                    webhook.secret.encode(),
                    body,
                    hashlib.sha256,
                ).hexdigest()
                if not hmac.compare_digest(f"sha256={expected}", signature):
                    continue  # Skip this webhook, signature invalid

            deliver_webhook_task.delay(
                str(webhook.id),
                event_type,
                {"headers": headers, "body": body.decode()},
            )

    return {"status": "accepted", "webhooks_triggered": len(webhooks)}


# GitHub-specific webhook endpoint
@router.post("/github/{project_slug}")
async def github_webhook(
    project_slug: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """GitHub webhook endpoint."""
    project_result = await db.execute(
        select(Project).where(Project.slug == project_slug)
    )
    project = project_result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    body = await request.body()
    headers = dict(request.headers)
    event = headers.get("X-GitHub-Event", "unknown")

    # Verify signature
    webhooks_result = await db.execute(
        select(Webhook).where(
            Webhook.project_id == project.id,
            Webhook.is_active == True,
        )
    )
    webhooks = webhooks_result.scalars().all()

    for webhook in webhooks:
        if event in [e.value for e in webhook.events] or "*" in [e.value for e in webhook.events]:
            if webhook.secret:
                signature = headers.get("X-Hub-Signature-256", "")
                expected = hmac.new(
                    webhook.secret.encode(),
                    body,
                    hashlib.sha256,
                ).hexdigest()
                if not hmac.compare_digest(f"sha256={expected}", signature):
                    continue

            deliver_webhook_task.delay(
                str(webhook.id),
                f"github.{event}",
                {"headers": headers, "body": body.decode()},
            )

    return {"status": "accepted"}


# GitLab-specific webhook endpoint
@router.post("/gitlab/{project_slug}")
async def gitlab_webhook(
    project_slug: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """GitLab webhook endpoint."""
    project_result = await db.execute(
        select(Project).where(Project.slug == project_slug)
    )
    project = project_result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    body = await request.body()
    headers = dict(request.headers)
    event = headers.get("X-Gitlab-Event", "unknown")

    # Verify token
    webhooks_result = await db.execute(
        select(Webhook).where(
            Webhook.project_id == project.id,
            Webhook.is_active == True,
        )
    )
    webhooks = webhooks_result.scalars().all()

    for webhook in webhooks:
        if event in [e.value for e in webhook.events] or "*" in [e.value for e in webhook.events]:
            if webhook.secret:
                token = headers.get("X-Gitlab-Token", "")
                if token != webhook.secret:
                    continue

            deliver_webhook_task.delay(
                str(webhook.id),
                f"gitlab.{event}",
                {"headers": headers, "body": body.decode()},
            )

    return {"status": "accepted"}