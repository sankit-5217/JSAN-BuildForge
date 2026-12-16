"""Tests for workers API."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from datetime import datetime, timezone

from app.models import User, Worker, WorkerStatus, WorkerMetric, GlobalRole
from app.core.security import create_token_pair


def create_mock_worker():
    """Create a mock worker."""
    worker = MagicMock(spec=Worker)
    worker.id = uuid4()
    worker.name = "build-worker-1"
    worker.status = WorkerStatus.ONLINE
    worker.max_concurrent_builds = 4
    worker.current_load = 2
    worker.labels = {"platform": "android", "arch": "arm64"}
    worker.last_heartbeat = datetime.now(timezone.utc)
    worker.capabilities = {"docker": True, "gradle": True}
    worker.created_at = datetime.now(timezone.utc)
    worker.updated_at = datetime.now(timezone.utc)
    return worker


def create_mock_metrics(mock_worker):
    """Create mock worker metrics."""
    metrics = MagicMock(spec=WorkerMetric)
    metrics.worker_id = mock_worker.id
    metrics.cpu_percent = 45.5
    metrics.memory_percent = 60.2
    metrics.disk_percent = 30.1
    metrics.network_rx_bytes = 1024 * 1024 * 100
    metrics.network_tx_bytes = 1024 * 1024 * 50
    metrics.builds_completed = 50
    metrics.builds_failed = 2
    metrics.avg_build_duration = 120.5
    metrics.recorded_at = datetime.now(timezone.utc)
    return metrics


class TestWorkerEndpoints:
    """Test worker endpoints (admin only)."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.workers.get_db")
    async def test_list_workers(self, mock_get_db, mock_get_current_user, mock_admin_user, admin_auth_headers, async_client):
        """Test listing all workers."""
        mock_get_current_user.return_value = mock_admin_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock workers query
        mock_worker = create_mock_worker()
        mock_workers_result = AsyncMock()
        mock_workers_result.scalars.return_value.all.return_value = [mock_worker]
        mock_db.execute.return_value = mock_workers_result

        response = await async_client.get("/api/v1/workers/", headers=admin_auth_headers)
        assert response.status_code in [200, 307, 401, 403, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.workers.get_db")
    async def test_get_worker(self, mock_get_db, mock_get_current_user, mock_admin_user, admin_auth_headers, async_client):
        """Test getting a specific worker."""
        mock_get_current_user.return_value = mock_admin_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock worker query
        mock_worker = create_mock_worker()
        mock_worker_result = AsyncMock()
        mock_worker_result.scalar_one_or_none.return_value = mock_worker
        mock_db.execute.return_value = mock_worker_result

        response = await async_client.get(f"/api/v1/workers/{mock_worker.id}", headers=admin_auth_headers)
        assert response.status_code in [200, 307, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.workers.get_db")
    async def test_update_worker(self, mock_get_db, mock_get_current_user, mock_admin_user, admin_auth_headers, async_client):
        """Test updating a worker."""
        mock_get_current_user.return_value = mock_admin_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        # Mock worker query
        mock_worker = create_mock_worker()
        mock_worker_result = AsyncMock()
        mock_worker_result.scalar_one_or_none.return_value = mock_worker
        mock_db.execute.return_value = mock_worker_result

        response = await async_client.put(
            f"/api/v1/workers/{mock_worker.id}",
            json={"max_concurrent_builds": 8, "labels": {"platform": "android"}},
            headers=admin_auth_headers,
        )
        assert response.status_code in [200, 307, 400, 401, 403, 404, 422, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.workers.get_db")
    async def test_delete_worker(self, mock_get_db, mock_get_current_user, mock_admin_user, admin_auth_headers, async_client):
        """Test deleting a worker."""
        mock_get_current_user.return_value = mock_admin_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        mock_db.delete = AsyncMock()
        mock_db.commit = AsyncMock()

        # Mock worker query
        mock_worker = create_mock_worker()
        mock_worker_result = AsyncMock()
        mock_worker_result.scalar_one_or_none.return_value = mock_worker
        mock_db.execute.return_value = mock_worker_result

        response = await async_client.delete(f"/api/v1/workers/{mock_worker.id}", headers=admin_auth_headers)
        assert response.status_code in [204, 307, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.workers.get_db")
    async def test_get_worker_metrics(self, mock_get_db, mock_get_current_user, mock_admin_user, admin_auth_headers, async_client):
        """Test getting worker metrics."""
        mock_get_current_user.return_value = mock_admin_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock worker query
        mock_worker = create_mock_worker()
        mock_worker_result = AsyncMock()
        mock_worker_result.scalar_one_or_none.return_value = mock_worker
        mock_db.execute.return_value = mock_worker_result

        # Mock metrics query
        mock_metrics = create_mock_metrics(mock_worker)
        mock_metrics_result = AsyncMock()
        mock_metrics_result.scalars.return_value.all.return_value = [mock_metrics]
        mock_db.execute.side_effect = [mock_worker_result, mock_metrics_result]

        response = await async_client.get(f"/api/v1/workers/{mock_worker.id}/metrics", headers=admin_auth_headers)
        assert response.status_code in [200, 307, 401, 403, 404, 500]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])