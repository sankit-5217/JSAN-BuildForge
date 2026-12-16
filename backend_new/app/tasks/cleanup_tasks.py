"""Celery tasks for cleanup and maintenance."""
from datetime import datetime, timezone, timedelta
from typing import List

from celery import shared_task
from celery.utils.log import get_task_logger

from app.core.celery_app import celery_app
from app.core.config import settings
from app.core.database import get_db_context
from app.models import Artifact, Build, BuildLog, BuildStatus, DownloadLink
from app.services.storage import storage_service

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


@shared_task
def cleanup_old_artifacts():
    """Delete artifacts older than retention period."""
    async def cleanup():
        async with get_db_context() as db:
            from sqlalchemy import select, and_
            from app.models.project import Project

            # Get projects with custom retention
            projects_result = await db.execute(select(Project))
            projects = {p.id: p.artifact_retention_days for p in projects_result.scalars().all()}

            default_retention = settings.DEFAULT_ARTIFACT_RETENTION_DAYS
            cutoff_base = datetime.now(timezone.utc) - timedelta(days=default_retention)

            # Find old artifacts
            result = await db.execute(
                select(Artifact).where(Artifact.created_at < cutoff_base)
            )
            old_artifacts = result.scalars().all()

            deleted_count = 0
            failed_count = 0

            for artifact in old_artifacts:
                # Check project-specific retention
                project_retention = projects.get(artifact.project_id, default_retention)
                project_cutoff = datetime.now(timezone.utc) - timedelta(days=project_retention)

                if artifact.created_at >= project_cutoff:
                    continue  # Not old enough for this project

                # Delete from storage
                try:
                    storage_service.delete_file(artifact.storage_key)
                except Exception as e:
                    logger.error(f"Failed to delete artifact {artifact.id} from storage: {e}")
                    failed_count += 1
                    continue

                # Delete download links first (cascade should handle this)
                # Then delete artifact
                await db.delete(artifact)
                deleted_count += 1

            await db.commit()
            logger.info(f"Cleaned up {deleted_count} artifacts, {failed_count} failed")
            return {"deleted": deleted_count, "failed": failed_count}

    return run_async(cleanup())


@shared_task
def cleanup_old_logs():
    """Delete build logs older than retention period."""
    async def cleanup():
        async with get_db_context() as db:
            from sqlalchemy import select, delete, and_
            from app.models.project import Project

            # Keep logs for completed builds for 90 days, failed for 180 days
            completed_cutoff = datetime.now(timezone.utc) - timedelta(days=90)
            failed_cutoff = datetime.now(timezone.utc) - timedelta(days=180)

            # Delete logs for completed builds older than 90 days
            result = await db.execute(
                select(Build.id).where(
                    and_(
                        Build.status.in_([BuildStatus.SUCCESS, BuildStatus.CANCELLED]),
                        Build.finished_at < completed_cutoff,
                    )
                )
            )
            completed_build_ids = [row[0] for row in result.all()]

            # Delete logs for failed builds older than 180 days
            result = await db.execute(
                select(Build.id).where(
                    and_(
                        Build.status == BuildStatus.FAILED,
                        Build.finished_at < failed_cutoff,
                    )
                )
            )
            failed_build_ids = [row[0] for row in result.all()]

            all_build_ids = completed_build_ids + failed_build_ids

            if all_build_ids:
                # Delete in batches
                batch_size = 1000
                total_deleted = 0
                for i in range(0, len(all_build_ids), batch_size):
                    batch = all_build_ids[i:i + batch_size]
                    await db.execute(
                        delete(BuildLog).where(BuildLog.build_id.in_(batch))
                    )
                    total_deleted += len(batch)

                await db.commit()
                logger.info(f"Deleted {total_deleted} build log entries")
                return total_deleted

            return 0

    return run_async(cleanup())


@shared_task
def cleanup_expired_download_links():
    """Clean up expired download links."""
    async def cleanup():
        async with get_db_context() as db:
            from sqlalchemy import select, delete
            now = datetime.now(timezone.utc)

            # Find expired links
            result = await db.execute(
                select(DownloadLink).where(
                    and_(
                        DownloadLink.expires_at.isnot(None),
                        DownloadLink.expires_at < now,
                        DownloadLink.is_active == True,
                    )
                )
            )
            expired_links = result.scalars().all()

            count = 0
            for link in expired_links:
                link.is_active = False
                count += 1

            # Also find links that exceeded max downloads
            result = await db.execute(
                select(DownloadLink).where(
                    and_(
                        DownloadLink.max_downloads.isnot(None),
                        DownloadLink.download_count >= DownloadLink.max_downloads,
                        DownloadLink.is_active == True,
                    )
                )
            )
            exceeded_links = result.scalars().all()

            for link in exceeded_links:
                link.is_active = False
                count += 1

            await db.commit()
            logger.info(f"Deactivated {count} expired/exceeded download links")
            return count

    return run_async(cleanup())


@shared_task
def cleanup_orphaned_files():
    """Clean up orphaned files in S3 (files not referenced in DB)."""
    async def cleanup():
        async with get_db_context() as db:
            from sqlalchemy import select

            # Get all storage keys from DB
            result = await db.execute(select(Artifact.storage_key))
            db_keys = {row[0] for row in result.all()}

            # List all files in S3 bucket
            prefix = "projects/"
            s3_files = storage_service.list_files(prefix, max_keys=10000)

            orphaned = []
            for obj in s3_files:
                if obj["Key"] not in db_keys:
                    orphaned.append(obj["Key"])

            # Delete orphaned files (with safety check - only delete if older than 7 days)
            cutoff = datetime.now(timezone.utc) - timedelta(days=7)
            deleted = 0

            for key in orphaned:
                obj_info = storage_service.get_file_metadata(key)
                if obj_info and obj_info["last_modified"].replace(tzinfo=timezone.utc) < cutoff:
                    try:
                        storage_service.delete_file(key)
                        deleted += 1
                    except Exception as e:
                        logger.error(f"Failed to delete orphaned file {key}: {e}")

            logger.info(f"Cleaned up {deleted} orphaned files from S3")
            return deleted

    return run_async(cleanup())


@shared_task
def cleanup_old_notifications():
    """Clean up old read notifications."""
    async def cleanup():
        async with get_db_context() as db:
            from sqlalchemy import select, delete
            from app.models.notification import Notification

            cutoff = datetime.now(timezone.utc) - timedelta(days=30)

            # Delete read notifications older than 30 days
            result = await db.execute(
                select(Notification.id).where(
                    and_(
                        Notification.read == True,
                        Notification.read_at < cutoff,
                    )
                ).limit(10000)
            )
            notification_ids = [row[0] for row in result.all()]

            if notification_ids:
                await db.execute(
                    delete(Notification).where(Notification.id.in_(notification_ids))
                )
                await db.commit()
                logger.info(f"Deleted {len(notification_ids)} old notifications")
                return len(notification_ids)

            return 0

    return run_async(cleanup())