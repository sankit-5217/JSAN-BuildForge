"""Notification API routes."""
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.api.deps import (
    require_auth,
    get_current_user,
)
from app.models import (
    Notification,
    NotificationChannel,
    NotificationType,
    User,
)
from app.schemas import (
    NotificationCreate,
    NotificationUpdate,
    NotificationResponse,
    NotificationListResponse,
    NotificationPreferencesUpdate,
    NotificationPreferencesResponse,
    NotificationChannelConfig,
)
from app.tasks.notification_tasks import send_notification

router = APIRouter()


@router.get("", response_model=NotificationListResponse)
async def list_notifications(
    unread_only: bool = Query(False),
    channel: Optional[NotificationChannel] = Query(None),
    type: Optional[NotificationType] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """List notifications for current user."""
    query = select(Notification).where(Notification.user_id == current_user.id)

    if unread_only:
        query = query.where(Notification.read_at.is_(None))
    if channel:
        query = query.where(Notification.channel == channel)
    if type:
        query = query.where(Notification.type == type)

    query = query.order_by(desc(Notification.created_at)).limit(limit).offset(offset)

    result = await db.execute(query)
    notifications = result.scalars().all()

    # Count total
    count_query = select(func.count(Notification.id)).where(Notification.user_id == current_user.id)
    if unread_only:
        count_query = count_query.where(Notification.read_at.is_(None))
    count_result = await db.execute(count_query)
    total = count_result.scalar()

    unread_count = await db.execute(
        select(func.count(Notification.id))
        .where(Notification.user_id == current_user.id, Notification.read_at.is_(None))
    )

    return NotificationListResponse(
        notifications=[NotificationResponse.model_validate(n) for n in notifications],
        total=total,
        unread_count=unread_count.scalar() or 0,
        limit=limit,
        offset=offset,
    )


@router.get("/{notification_id}", response_model=NotificationResponse)
async def get_notification(
    notification_id: UUID,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get notification by ID."""
    notification = await db.get(Notification, notification_id)
    if not notification or notification.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Notification not found")

    return NotificationResponse.model_validate(notification)


@router.put("/{notification_id}", response_model=NotificationResponse)
async def update_notification(
    notification_id: UUID,
    request: NotificationUpdate,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Update notification (mark read/unread)."""
    notification = await db.get(Notification, notification_id)
    if not notification or notification.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Notification not found")

    if request.read is not None:
        from datetime import datetime, timezone
        if request.read and not notification.read_at:
            notification.read_at = datetime.now(timezone.utc)
        elif not request.read:
            notification.read_at = None

    await db.commit()
    await db.refresh(notification)

    return NotificationResponse.model_validate(notification)


@router.post("/{notification_id}/read", response_model=NotificationResponse)
async def mark_notification_read(
    notification_id: UUID,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Mark notification as read."""
    notification = await db.get(Notification, notification_id)
    if not notification or notification.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Notification not found")

    if not notification.read_at:
        from datetime import datetime, timezone
        notification.read_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(notification)

    return NotificationResponse.model_validate(notification)


@router.post("/read-all", status_code=status.HTTP_204_NO_CONTENT)
async def mark_all_read(
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Mark all notifications as read."""
    from datetime import datetime, timezone
    await db.execute(
        Notification.__table__.update()
        .where(Notification.user_id == current_user.id, Notification.read_at.is_(None))
        .values(read_at=datetime.now(timezone.utc))
    )
    await db.commit()


@router.delete("/{notification_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_notification(
    notification_id: UUID,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Delete notification."""
    notification = await db.get(Notification, notification_id)
    if not notification or notification.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Notification not found")

    await db.delete(notification)
    await db.commit()


# Notification Preferences
@router.get("/preferences", response_model=NotificationPreferencesResponse)
async def get_notification_preferences(
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get user's notification preferences."""
    # In a real implementation, this would come from a user_preferences table
    # For now, return defaults
    return NotificationPreferencesResponse(
        user_id=str(current_user.id),
        email_enabled=current_user.email_notifications_enabled,
        push_enabled=current_user.push_notifications_enabled,
        slack_enabled=current_user.slack_notifications_enabled,
        channels={
            "email": NotificationChannelConfig(
                enabled=current_user.email_notifications_enabled,
                types=[t.value for t in NotificationType],
            ),
            "push": NotificationChannelConfig(
                enabled=current_user.push_notifications_enabled,
                types=[t.value for t in NotificationType],
            ),
            "slack": NotificationChannelConfig(
                enabled=current_user.slack_notifications_enabled,
                types=[t.value for t in NotificationType],
            ),
            "in_app": NotificationChannelConfig(
                enabled=True,
                types=[t.value for t in NotificationType],
            ),
        },
    )


@router.put("/preferences", response_model=NotificationPreferencesResponse)
async def update_notification_preferences(
    request: NotificationPreferencesUpdate,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Update user's notification preferences."""
    if request.email_enabled is not None:
        current_user.email_notifications_enabled = request.email_enabled
    if request.push_enabled is not None:
        current_user.push_notifications_enabled = request.push_enabled
    if request.slack_enabled is not None:
        current_user.slack_notifications_enabled = request.slack_enabled

    # In a real implementation, would save per-channel per-type preferences

    await db.commit()
    await db.refresh(current_user)

    return NotificationPreferencesResponse(
        user_id=str(current_user.id),
        email_enabled=current_user.email_notifications_enabled,
        push_enabled=current_user.push_notifications_enabled,
        slack_enabled=current_user.slack_notifications_enabled,
        channels={
            "email": NotificationChannelConfig(
                enabled=current_user.email_notifications_enabled,
                types=[t.value for t in NotificationType],
            ),
            "push": NotificationChannelConfig(
                enabled=current_user.push_notifications_enabled,
                types=[t.value for t in NotificationType],
            ),
            "slack": NotificationChannelConfig(
                enabled=current_user.slack_notifications_enabled,
                types=[t.value for t in NotificationType],
            ),
            "in_app": NotificationChannelConfig(
                enabled=True,
                types=[t.value for t in NotificationType],
            ),
        },
    )


# Admin endpoints
@router.post("/admin/send", status_code=status.HTTP_202_ACCEPTED)
async def send_notification_admin(
    request: NotificationCreate,
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Send notification (admin only)."""
    if current_user.global_role.value != "ADMIN":
        raise HTTPException(status_code=403, detail="Admin access required")

    # Validate target user
    target_user = await db.get(User, request.user_id)
    if not target_user:
        raise HTTPException(status_code=404, detail="Target user not found")

    # Create notification
    notification = Notification(
        user_id=request.user_id,
        project_id=request.project_id,
        event=request.event,
        channel=request.channel,
        title=request.title,
        message=request.message,
        metadata=request.metadata,
    )
    db.add(notification)
    await db.commit()
    await db.refresh(notification)

    # Send async
    send_notification.delay(str(notification.id))

    return {"notification_id": str(notification.id), "status": "queued"}


@router.post("/admin/broadcast", status_code=status.HTTP_202_ACCEPTED)
async def broadcast_notification(
    request: NotificationCreate,
    user_ids: List[UUID],
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Broadcast notification to multiple users (admin only)."""
    if current_user.global_role.value != "ADMIN":
        raise HTTPException(status_code=403, detail="Admin access required")

    if not user_ids:
        raise HTTPException(status_code=400, detail="No target users specified")

    # Validate users exist
    users_result = await db.execute(
        select(User.id).where(User.id.in_(user_ids))
    )
    valid_user_ids = [str(u) for u in users_result.scalars().all()]

    # Create notifications
    notifications = []
    for user_id in valid_user_ids:
        notification = Notification(
            user_id=user_id,
            event=request.event,
            channel=request.channel,
            title=request.title,
            message=request.message,
            metadata=request.metadata,
        )
        db.add(notification)
        notifications.append(notification)

    await db.commit()

    # Send async
    for notification in notifications:
        send_notification.delay(str(notification.id))

    return {"sent": len(notifications), "status": "queued"}


@router.get("/admin/stats")
async def get_notification_stats(
    current_user: User = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
):
    """Get notification statistics (admin only)."""
    if current_user.global_role.value != "ADMIN":
        raise HTTPException(status_code=403, detail="Admin access required")

    stats = await db.execute(
        select(
            Notification.channel,
            Notification.type,
            func.count(Notification.id).label("count"),
            func.sum(case((Notification.read_at.isnot(None), 1), else_=0)).label("read"),
        )
        .group_by(Notification.channel, Notification.type)
    )

    return {
        "by_channel_type": [
            {
                "channel": row.channel.value,
                "type": row.type.value,
                "total": row.count,
                "read": row.read or 0,
                "unread": row.count - (row.read or 0),
            }
            for row in stats
        ],
    }