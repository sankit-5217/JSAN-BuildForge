"""Celery tasks for scheduled builds and cron jobs."""
import json
from datetime import datetime, timezone
from typing import List, Optional

from celery import shared_task
from celery.utils.log import get_task_logger
from croniter import croniter

from app.core.celery_app import celery_app
from app.core.config import settings
from app.core.database import get_db_context
from app.models import Build, BuildTrigger, BuildEnvironment, Project, BuildTemplate, SecretReference
from app.tasks.build_tasks import execute_build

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
def trigger_scheduled_builds():
    """Check and trigger scheduled builds based on cron expressions."""
    async def trigger():
        async with get_db_context() as db:
            from sqlalchemy import select

            # Get projects with scheduled builds enabled
            result = await db.execute(
                select(Project).where(
                    Project.is_active == True,
                    # TODO: Add scheduled_build_config field to Project model
                )
            )
            projects = result.scalars().all()

            triggered = 0
            for project in projects:
                # TODO: Implement scheduled build config per project
                # For now, this is a placeholder
                pass

            return triggered

    return run_async(trigger())


@shared_task
def process_git_webhook(
    project_id: str,
    event_type: str,
    payload: dict,
    headers: dict = None,
):
    """Process incoming Git webhook and trigger builds if configured."""
    async def process():
        async with get_db_context() as db:
            project = await db.get(Project, project_id)
            if not project or not project.is_active:
                logger.warning(f"Project {project_id} not found or inactive")
                return

            # Check if this event should trigger a build
            should_trigger, branch, commit_sha, commit_msg = _evaluate_webhook(
                event_type, payload, project
            )

            if not should_trigger:
                logger.info(f"Webhook event {event_type} does not trigger build for project {project_id}")
                return

            # Create build
            build = Build(
                project_id=project.id,
                number=_get_next_build_number(project.id),
                status="PENDING",
                trigger=BuildTrigger.PUSH,
                environment=BuildEnvironment.DEVELOPMENT,
                branch=branch,
                commit_sha=commit_sha,
                commit_message=commit_msg,
                triggered_by_id=_get_system_user_id(),
            )
            db.add(build)
            await db.commit()
            await db.refresh(build)

            # Queue build execution
            execute_build.delay(str(build.id))

            logger.info(f"Triggered build #{build.number} for project {project.name} from webhook")
            return str(build.id)

    return run_async(process())


def _evaluate_webhook(event_type: str, payload: dict, project) -> tuple:
    """Evaluate if webhook should trigger a build."""
    # Default: trigger on push to configured branch
    if event_type in ("push", "push_events"):
        ref = payload.get("ref", "")
        branch = ref.replace("refs/heads/", "")
        commit_sha = payload.get("after") or payload.get("head_commit", {}).get("id")
        commit_msg = payload.get("head_commit", {}).get("message")

        # Check if branch matches
        if branch == project.repository_branch:
            return True, branch, commit_sha, commit_msg

    elif event_type in ("pull_request", "merge_request"):
        action = payload.get("action")
        if action in ("opened", "synchronize", "reopened"):
            pr = payload.get("pull_request") or payload.get("merge_request")
            branch = pr.get("head", {}).get("ref") or pr.get("source_branch")
            commit_sha = pr.get("head", {}).get("sha") or pr.get("last_commit", {}).get("id")
            commit_msg = pr.get("title")
            return True, branch, commit_sha, commit_msg

    return False, None, None, None


def _get_next_build_number(project_id: str) -> int:
    """Get the next build number for a project."""
    # This would be done in the DB transaction
    return 1  # Placeholder


def _get_system_user_id() -> str:
    """Get system user ID for automated builds."""
    # Return a fixed system user UUID
    return "00000000-0000-0000-0000-000000000000"


@shared_task
def schedule_build(
    project_id: str,
    branch: str,
    commit_sha: str,
    commit_message: str,
    environment: str = "development",
    build_template_id: Optional[str] = None,
    triggered_by_id: Optional[str] = None,
):
    """Schedule a build (called from API)."""
    async def schedule():
        async with get_db_context() as db:
            project = await db.get(Project, project_id)
            if not project:
                raise Exception(f"Project {project_id} not found")

            # Get next build number
            from sqlalchemy import select, func
            result = await db.execute(
                select(func.max(Build.number)).where(Build.project_id == project_id)
            )
            max_number = result.scalar() or 0

            build = Build(
                project_id=project.id,
                number=max_number + 1,
                status="PENDING",
                trigger=BuildTrigger.API,
                environment=BuildEnvironment(environment),
                branch=branch,
                commit_sha=commit_sha,
                commit_message=commit_message,
                triggered_by_id=triggered_by_id or _get_system_user_id(),
                build_template_id=build_template_id,
            )
            db.add(build)
            await db.commit()
            await db.refresh(build)

            # Queue build execution
            execute_build.delay(str(build.id))

            return str(build.id)

    return run_async(schedule())


@shared_task
def retry_build(build_id: str, triggered_by_id: str):
    """Retry a failed or cancelled build."""
    async def retry():
        async with get_db_context() as db:
            original_build = await db.get(Build, build_id)
            if not original_build:
                raise Exception(f"Build {build_id} not found")

            if original_build.status not in ("FAILED", "CANCELLED"):
                raise Exception(f"Cannot retry build with status {original_build.status}")

            # Get next build number
            from sqlalchemy import select, func
            result = await db.execute(
                select(func.max(Build.number)).where(Build.project_id == original_build.project_id)
            )
            max_number = result.scalar() or 0

            new_build = Build(
                project_id=original_build.project_id,
                number=max_number + 1,
                status="PENDING",
                trigger=BuildTrigger.RETRY,
                environment=original_build.environment,
                branch=original_build.branch,
                commit_sha=original_build.commit_sha,
                commit_message=original_build.commit_message,
                triggered_by_id=triggered_by_id,
                build_template_id=original_build.build_template_id,
            )
            db.add(new_build)
            await db.commit()
            await db.refresh(new_build)

            # Queue build execution
            execute_build.delay(str(new_build.id))

            return str(new_build.id)

    return run_async(retry())


@shared_task
def cancel_build(build_id: str):
    """Cancel a pending or running build."""
    async def cancel():
        async with get_db_context() as db:
            build = await db.get(Build, build_id)
            if not build:
                raise Exception(f"Build {build_id} not found")

            if build.status in ("SUCCESS", "FAILED", "CANCELLED"):
                raise Exception(f"Cannot cancel build with status {build.status}")

            build.status = "CANCELLED"
            build.finished_at = datetime.now(timezone.utc)
            build.error_message = "Build cancelled by user"

            # If running, we'd need to signal the worker to stop
            # This is a simplified version

            await db.commit()
            return True

    return run_async(cancel())


@shared_task
def sync_project_secrets_task(project_id: str, secret_id: Optional[str] = None):
    """Sync secret references from OpenBao (update last_synced_at)."""
    async def sync():
        async with get_db_context() as db:
            from app.services.openbao import openbao_service
            from sqlalchemy import select

            if secret_id:
                secret = await db.get(SecretReference, secret_id)
                if not secret:
                    logger.warning(f"Secret {secret_id} not found")
                    return False
                secrets = [secret]
            else:
                result = await db.execute(
                    select(SecretReference).where(SecretReference.project_id == project_id)
                )
                secrets = result.scalars().all()

            synced = 0
            for secret in secrets:
                try:
                    secret_data = await openbao_service.read_secret(secret.vault_path)
                    if secret_data and secret.vault_key in secret_data:
                        secret.last_synced_at = datetime.now(timezone.utc)
                        synced += 1
                except Exception as e:
                    logger.error(f"Failed to sync secret {secret.id}: {e}")

            await db.commit()
            logger.info(f"Synced {synced} secrets for project {project_id}")
            return synced > 0

    return run_async(sync())