"""Celery application configuration."""
from celery import Celery
from celery.schedules import crontab

from app.core.config import settings


def create_celery_app() -> Celery:
    """Create and configure Celery app."""
    celery_app = Celery(
        "buildforge",
        broker=settings.CELERY_BROKER_URL,
        backend=settings.CELERY_RESULT_BACKEND,
        include=[
            "app.tasks.build_tasks",
            "app.tasks.worker_tasks",
            "app.tasks.cleanup_tasks",
            "app.tasks.notification_tasks",
            "app.tasks.scheduled_tasks",
            "app.tasks.webhook_tasks",
        ],
    )

    # Configuration
    celery_app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        task_track_started=settings.CELERY_TASK_TRACK_STARTED,
        task_time_limit=settings.CELERY_TASK_TIME_LIMIT,
        task_soft_time_limit=settings.CELERY_TASK_TIME_LIMIT - 60,
        worker_prefetch_multiplier=settings.CELERY_WORKER_PREFETCH_MULTIPLIER,
        worker_max_tasks_per_child=100,
        result_expires=86400,  # 24 hours
        task_routes={
            "app.tasks.build_tasks.execute_build": {"queue": "builds"},
            "app.tasks.build_tasks.stream_build_logs": {"queue": "logs"},
            "app.tasks.worker_tasks.worker_heartbeat": {"queue": "workers"},
            "app.tasks.cleanup_tasks.cleanup_old_artifacts": {"queue": "maintenance"},
            "app.tasks.cleanup_tasks.cleanup_old_logs": {"queue": "maintenance"},
            "app.tasks.notification_tasks.send_notification": {"queue": "notifications"},
            "app.tasks.scheduled_tasks.trigger_scheduled_builds": {"queue": "scheduler"},
        },
        beat_schedule={
            # Every minute: check for scheduled builds
            "trigger-scheduled-builds": {
                "task": "app.tasks.scheduled_tasks.trigger_scheduled_builds",
                "schedule": 60.0,
            },
            # Every 5 minutes: worker health check
            "worker-health-check": {
                "task": "app.tasks.worker_tasks.check_worker_health",
                "schedule": 300.0,
            },
            # Daily at 2 AM: cleanup old artifacts
            "cleanup-old-artifacts": {
                "task": "app.tasks.cleanup_tasks.cleanup_old_artifacts",
                "schedule": crontab(hour=2, minute=0),
            },
            # Daily at 3 AM: cleanup old logs
            "cleanup-old-logs": {
                "task": "app.tasks.cleanup_tasks.cleanup_old_logs",
                "schedule": crontab(hour=3, minute=0),
            },
            # Every hour: stuck build detection
            "detect-stuck-builds": {
                "task": "app.tasks.build_tasks.detect_stuck_builds",
                "schedule": 3600.0,
            },
        },
    )

    return celery_app


celery_app = create_celery_app()

# Async session factory for Celery tasks
from app.core.database import AsyncSessionLocal as async_session_factory