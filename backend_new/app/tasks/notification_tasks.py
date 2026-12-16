"""Celery tasks for notifications."""
import json
import smtplib
from datetime import datetime, timezone
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import List, Optional

import httpx

from celery import shared_task
from celery.utils.log import get_task_logger

from app.core.celery_app import celery_app
from app.core.config import settings
from app.core.database import get_db_context
from app.models import (
    Notification,
    NotificationPreference,
    NotificationChannel,
    NotificationEvent,
    Project,
    User,
)

logger = get_task_logger(__name__)


def run_async(coro):
    """Run an async function in a sync context."""
    import asyncio
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_notification(self, notification_id: str):
    """Send a notification via the appropriate channel."""
    async def send():
        async with get_db_context() as db:
            notification = await db.get(Notification, notification_id)
            if not notification:
                logger.error(f"Notification {notification_id} not found")
                return

            if notification.delivery_status == "sent":
                return

            try:
                if notification.channel == NotificationChannel.EMAIL:
                    await _send_email(notification, db)
                elif notification.channel == NotificationChannel.SLACK:
                    await _send_slack(notification)
                elif notification.channel == NotificationChannel.TEAMS:
                    await _send_teams(notification)
                elif notification.channel == NotificationChannel.WEBHOOK:
                    await _send_webhook(notification)
                elif notification.channel == NotificationChannel.IN_APP:
                    # Already created in DB, just mark as sent
                    pass

                notification.delivery_status = "sent"
                notification.sent_at = datetime.now(timezone.utc)
                await db.commit()

            except Exception as e:
                logger.error(f"Failed to send notification {notification_id}: {e}")
                notification.delivery_status = "failed"
                notification.delivery_error = str(e)
                await db.commit()
                raise

    run_async(send())


async def _send_email(notification: Notification, db):
    """Send email notification."""
    if not settings.SMTP_HOST or not settings.SMTP_USER:
        raise Exception("SMTP not configured")

    # Get user email
    user = await db.get(User, notification.user_id)
    if not user or not user.email:
        raise Exception("User email not found")

    msg = MIMEMultipart()
    msg["From"] = settings.SMTP_FROM or settings.SMTP_USER
    msg["To"] = user.email
    msg["Subject"] = f"[BuildForge] {notification.title}"

    html = f"""
    <html>
    <body>
        <h2>{notification.title}</h2>
        <p>{notification.message}</p>
        <hr>
        <p><small>BuildForge Notification</small></p>
    </body>
    </html>
    """
    msg.attach(MIMEText(html, "html"))

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
        server.starttls()
        server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(msg)


async def _send_slack(notification: Notification):
    """Send Slack notification."""
    webhook_url = settings.SLACK_WEBHOOK_URL
    if notification.project_id:
        # TODO: Get project-specific webhook
        pass

    if not webhook_url:
        raise Exception("Slack webhook not configured")

    payload = {
        "text": f"*{notification.title}*",
        "blocks": [
            {"type": "header", "text": {"type": "plain_text", "text": notification.title}},
            {"type": "section", "text": {"type": "mrkdwn", "text": notification.message}},
        ],
    }

    async with httpx.AsyncClient() as client:
        response = await client.post(webhook_url, json=payload)
        response.raise_for_status()


async def _send_teams(notification: Notification):
    """Send Microsoft Teams notification."""
    webhook_url = settings.TEAMS_WEBHOOK_URL
    if notification.project_id:
        # TODO: Get project-specific webhook
        pass

    if not webhook_url:
        raise Exception("Teams webhook not configured")

    payload = {
        "@type": "MessageCard",
        "@context": "http://schema.org/extensions",
        "themeColor": "00D4AA",
        "summary": notification.title,
        "sections": [{
            "activityTitle": notification.title,
            "text": notification.message,
        }],
    }

    async with httpx.AsyncClient() as client:
        response = await client.post(webhook_url, json=payload)
        response.raise_for_status()


async def _send_webhook(notification: Notification):
    """Send generic webhook notification."""
    # TODO: Get webhook URL from project settings
    webhook_url = getattr(notification, "webhook_url", None)
    if not webhook_url:
        raise Exception("Webhook URL not configured")

    payload = {
        "event": notification.event.value if hasattr(notification.event, "value") else str(notification.event),
        "title": notification.title,
        "message": notification.message,
        "metadata": notification.metadata,
        "timestamp": notification.created_at.isoformat(),
    }

    async with httpx.AsyncClient() as client:
        response = await client.post(webhook_url, json=payload, timeout=10)
        response.raise_for_status()


@shared_task
def create_notifications_for_event(
    event: str,
    project_id: Optional[str],
    title: str,
    message: str,
    metadata: dict = None,
    user_ids: List[str] = None,
):
    """Create notifications for all users who have preferences for this event."""
    from app.models.notification import NotificationEvent, NotificationChannel

    async def create():
        async with get_db_context() as db:
            from sqlalchemy import select

            evt = NotificationEvent(event)

            # Get users with preferences for this event
            query = select(NotificationPreference).where(
                NotificationPreference.event == evt,
                NotificationPreference.enabled == True,
            )

            if project_id:
                query = query.where(
                    (NotificationPreference.project_id == project_id) |
                    (NotificationPreference.project_id.is_(None))
                )
            else:
                query = query.where(NotificationPreference.project_id.is_(None))

            if user_ids:
                query = query.where(NotificationPreference.user_id.in_(user_ids))

            result = await db.execute(query)
            preferences = result.scalars().all()

            created = 0
            for pref in preferences:
                notification = Notification(
                    user_id=pref.user_id,
                    project_id=project_id,
                    event=evt,
                    channel=pref.channel,
                    title=title,
                    message=message,
                    metadata=metadata or {},
                )
                db.add(notification)
                created += 1

            await db.commit()
            return created

    return run_async(create())


@shared_task
def notify_build_started(build_id: str):
    """Send build started notifications."""
    async def notify():
        async with get_db_context() as db:
            from sqlalchemy import select
            from app.models.build import Build

            build = await db.get(Build, build_id)
            if not build:
                return

            project = await db.get(Project, build.project_id)
            if not project:
                return

            await create_notifications_for_event(
                event="build_started",
                project_id=str(project.id),
                title=f"Build #{build.number} Started",
                message=f"Build #{build.number} for {project.name} has started on branch {build.branch}",
                metadata={"build_id": str(build.id), "project_id": str(project.id)},
            )

    run_async(notify())


@shared_task
def notify_build_completed(build_id: str, success: bool):
    """Send build completed notifications."""
    async def notify():
        async with get_db_context() as db:
            from sqlalchemy import select
            from app.models.build import Build, BuildStatus

            build = await db.get(Build, build_id)
            if not build:
                return

            project = await db.get(Project, build.project_id)
            if not project:
                return

            event = "build_success" if success else "build_failed"
            title = f"Build #{build.number} {'Succeeded' if success else 'Failed'}"
            message = f"Build #{build.number} for {project.name} {'completed successfully' if success else 'failed'}."

            if not success and build.error_message:
                message += f" Error: {build.error_message}"

            await create_notifications_for_event(
                event=event,
                project_id=str(project.id),
                title=title,
                message=message,
                metadata={"build_id": str(build.id), "project_id": str(project.id), "success": success},
            )

    run_async(notify())


@shared_task
def notify_worker_offline(worker_id: str):
    """Send worker offline notification."""
    async def notify():
        async with get_db_context() as db:
            worker = await db.get(Worker, worker_id)
            if not worker:
                return

            await create_notifications_for_event(
                event="worker_offline",
                project_id=None,
                title=f"Worker Offline: {worker.name}",
                message=f"Worker {worker.name} has gone offline. Current load: {worker.current_load}/{worker.max_parallel}",
                metadata={"worker_id": str(worker.id)},
                user_ids=[],  # Notify admins only - would filter by role
            )

    run_async(notify())


@shared_task
def notify_release_approval_required(release_id: str):
    """Send release approval required notification."""
    async def notify():
        async with get_db_context() as db:
            release = await db.get(Release, release_id)
            if not release:
                return

            project = await db.get(Project, release.project_id)
            if not project:
                return

            await create_notifications_for_event(
                event="release_approval_required",
                project_id=str(project.id),
                title=f"Release Approval Required: {release.version}",
                message=f"Release {release.version} for {project.name} requires approval before publishing.",
                metadata={"release_id": str(release.id), "project_id": str(project.id)},
            )

    run_async(notify())