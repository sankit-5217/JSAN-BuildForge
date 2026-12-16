"""Celery tasks for worker management."""
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional
import psutil
import platform

from celery import shared_task
from celery.utils.log import get_task_logger

from app.core.celery_app import celery_app
from app.core.config import settings
from app.core.database import get_db_context
from app.models import Worker, WorkerStatus, WorkerMetric, WorkerCapability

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
def worker_heartbeat(worker_id: str, capabilities: list = None, system_info: dict = None):
    """Process worker heartbeat and update status."""
    async def update():
        async with get_db_context() as db:
            worker = await db.get(Worker, worker_id)
            if not worker:
                # Create new worker
                worker = Worker(
                    id=worker_id,
                    name=system_info.get("hostname", worker_id) if system_info else worker_id,
                    status=WorkerStatus.ONLINE,
                    capabilities=capabilities or [],
                    max_parallel=system_info.get("max_parallel", 1) if system_info else 1,
                    hostname=system_info.get("hostname") if system_info else None,
                    os=system_info.get("os") if system_info else None,
                    architecture=system_info.get("architecture") if system_info else None,
                    cpu_cores=system_info.get("cpu_cores") if system_info else None,
                    memory_gb=system_info.get("memory_gb") if system_info else None,
                    disk_gb=system_info.get("disk_gb") if system_info else None,
                    agent_version=system_info.get("agent_version") if system_info else None,
                )
                db.add(worker)
            else:
                worker.status = WorkerStatus.ONLINE
                worker.last_seen_at = datetime.now(timezone.utc)
                worker.last_heartbeat_at = datetime.now(timezone.utc)
                if capabilities:
                    worker.capabilities = capabilities

                # Record metrics
                if system_info:
                    metric = WorkerMetric(
                        worker_id=worker.id,
                        cpu_percent=system_info.get("cpu_percent"),
                        memory_percent=system_info.get("memory_percent"),
                        disk_percent=system_info.get("disk_percent"),
                        network_rx_mb=system_info.get("network_rx_mb"),
                        network_tx_mb=system_info.get("network_tx_mb"),
                        active_builds=worker.current_load,
                    )
                    db.add(metric)

            await db.commit()
            return worker.id

    return run_async(update())


@shared_task
def check_worker_health():
    """Check health of all workers and mark offline ones."""
    async def check():
        async with get_db_context() as db:
            from sqlalchemy import select
            cutoff = datetime.now(timezone.utc) - timedelta(minutes=5)

            result = await db.execute(
                select(Worker).where(
                    Worker.status.in_([WorkerStatus.ONLINE, WorkerStatus.BUSY]),
                    Worker.last_heartbeat_at < cutoff,
                )
            )
            stale_workers = result.scalars().all()

            count = 0
            for worker in stale_workers:
                worker.status = WorkerStatus.OFFLINE
                count += 1
                logger.warning(f"Worker {worker.name} marked as offline")

            # Also check for stuck builds on these workers
            from app.models.build import Build, BuildStatus
            for worker in stale_workers:
                build_result = await db.execute(
                    select(Build).where(
                        Build.worker_id == worker.id,
                        Build.status.in_([BuildStatus.QUEUED, BuildStatus.RUNNING]),
                    )
                )
                stuck_builds = build_result.scalars().all()
                for build in stuck_builds:
                    build.status = BuildStatus.PENDING
                    build.worker_id = None
                    build.queued_at = None
                    build.error_message = "Worker lost connection - build requeued"
                    logger.warning(f"Build {build.id} requeued due to worker {worker.name} offline")

            await db.commit()
            return count

    return run_async(check())


@shared_task
def collect_worker_metrics(worker_id: str):
    """Collect system metrics from a worker."""
    async def collect():
        async with get_db_context() as db:
            worker = await db.get(Worker, worker_id)
            if not worker:
                return

            # Collect metrics using psutil
            cpu_percent = psutil.cpu_percent(interval=1)
            memory = psutil.virtual_memory()
            disk = psutil.disk_usage("/")
            net_io = psutil.net_io_counters()

            metric = WorkerMetric(
                worker_id=worker.id,
                cpu_percent=cpu_percent,
                memory_percent=memory.percent,
                disk_percent=disk.percent,
                network_rx_mb=net_io.bytes_recv / (1024 * 1024) if net_io else 0,
                network_tx_mb=net_io.bytes_sent / (1024 * 1024) if net_io else 0,
                active_builds=worker.current_load,
            )
            db.add(metric)

            # Update worker system info if not set
            if not worker.os:
                worker.os = f"{platform.system()} {platform.release()}"
            if not worker.architecture:
                worker.architecture = platform.machine()
            if not worker.cpu_cores:
                worker.cpu_cores = psutil.cpu_count()
            if not worker.memory_gb:
                worker.memory_gb = round(memory.total / (1024**3), 1)
            if not worker.disk_gb:
                worker.disk_gb = round(disk.total / (1024**3), 1)

            await db.commit()

    run_async(collect())


@shared_task
def register_worker(
    name: str,
    capabilities: list,
    max_parallel: int = 1,
    system_info: dict = None,
) -> str:
    """Register a new worker or update existing."""
    import uuid
    worker_id = str(uuid.uuid4())

    async def register():
        async with get_db_context() as db:
            from sqlalchemy import select
            result = await db.execute(
                select(Worker).where(Worker.name == name)
            )
            worker = result.scalar_one_or_none()

            if worker:
                worker.capabilities = capabilities
                worker.max_parallel = max_parallel
                worker.status = WorkerStatus.ONLINE
                worker.last_seen_at = datetime.now(timezone.utc)
                worker.last_heartbeat_at = datetime.now(timezone.utc)
            else:
                worker = Worker(
                    id=worker_id,
                    name=name,
                    capabilities=capabilities,
                    max_parallel=max_parallel,
                    status=WorkerStatus.ONLINE,
                    hostname=system_info.get("hostname") if system_info else None,
                    os=system_info.get("os") if system_info else None,
                    architecture=system_info.get("architecture") if system_info else None,
                    cpu_cores=system_info.get("cpu_cores") if system_info else None,
                    memory_gb=system_info.get("memory_gb") if system_info else None,
                    disk_gb=system_info.get("disk_gb") if system_info else None,
                    agent_version=system_info.get("agent_version") if system_info else None,
                    last_seen_at=datetime.now(timezone.utc),
                    last_heartbeat_at=datetime.now(timezone.utc),
                )
                db.add(worker)

            await db.commit()
            return str(worker.id)

    return run_async(register())


@shared_task
def unregister_worker(worker_id: str):
    """Unregister a worker (mark as offline)."""
    async def unregister():
        async with get_db_context() as db:
            worker = await db.get(Worker, worker_id)
            if worker:
                worker.status = WorkerStatus.OFFLINE
                await db.commit()
            return worker_id

    run_async(unregister())


@shared_task
def process_worker_heartbeat_task(
    worker_id: str,
    status: str,
    current_load: int,
    metrics: dict = None,
):
    """Process worker heartbeat from build worker."""
    async def process():
        async with get_db_context() as db:
            from sqlalchemy import select
            worker = await db.get(Worker, worker_id)
            if not worker:
                return

            from app.models import WorkerStatus, WorkerMetric
            worker.status = WorkerStatus(status)
            worker.current_load = current_load
            worker.last_heartbeat_at = datetime.now(timezone.utc)
            worker.last_seen_at = datetime.now(timezone.utc)

            if metrics:
                metric = WorkerMetric(
                    worker_id=worker.id,
                    cpu_percent=metrics.get("cpu_percent"),
                    memory_percent=metrics.get("memory_percent"),
                    disk_percent=metrics.get("disk_percent"),
                    network_rx_mb=metrics.get("network_rx_mb"),
                    network_tx_mb=metrics.get("network_tx_mb"),
                    active_builds=current_load,
                )
                db.add(metric)

            await db.commit()

    run_async(process())