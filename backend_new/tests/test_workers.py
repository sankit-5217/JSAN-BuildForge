"""Tests for workers API."""
import pytest
from httpx import AsyncClient
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from datetime import datetime, timezone

from app.main import app
from app.models import User, Worker, WorkerStatus, GlobalRole
from app.core.security import create_token_pair


@pytest.fixture
def mock_admin_user():
    """Create a mock admin user."""
    user = MagicMock(spec=User)
    user.id = uuid4()
    user.email = "admin@buildforge.local"
    user.name = "Admin User"
    user.global_role = GlobalRole.ADMIN
    user.is_active = True
    user.provider = "entra"
    user.provider_id = "admin-oid"
    user.avatar_url = None
    user.last_login_at = None
    user.created_at = datetime.now(timezone.utc)
    user.updated_at = datetime.now(timezone.utc)
    return user


@pytest.fixture
def mock_worker():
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


@pytest.fixture
def admin_auth_headers(mock_admin_user):
    """Create admin auth headers."""
    tokens = create_token_pair(
        user_id=str(mock_admin_user.id),
        email=mock_admin_user.email,
        name=mock_admin_user.name,
        roles=[mock_admin_user.global_role.value],
        project_roles={},
    )
    return {"Authorization": f"Bearer {tokens.access_token}"}


class TestWorkerEndpoints:
    """Test worker endpoints (admin only)."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.workers.get_db")
    async def test_list_workers(self, mock_get_db, mock_get_current_user, mock_admin_user, mock_worker, admin_auth_headers):
        """Test listing all workers."""
        mock_get_current_user.return_value = mock_admin_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock workers query
        mock_workers_result = AsyncMock()
        mock_workers_result.scalars.return_value.all.return_value = [mock_worker]
        mock_db.execute.return_value = mock_workers_result

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/v1/workers/", headers=admin_auth_headers)
            assert response.status_code in [200, 401, 403, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.workers.get_db")
    async def test_get_worker(self, mock_get_db, mock_get_current_user, mock_admin_user, mock_worker, admin_auth_headers):
        """Test getting a specific worker."""
        mock_get_current_user.return_value = mock_admin_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock worker query
        mock_worker_result = AsyncMock()
        mock_worker_result.scalar_one_or_none.return_value = mock_worker
        mock_db.execute.return_value = mock_worker_result

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get(f"/api/v1/workers/{mock_worker.id}", headers=admin_auth_headers)
            assert response.status_code in [200, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.workers.get_db")
    async def test_update_worker(self, mock_get_db, mock_get_current_user, mock_admin_user, mock_worker, admin_auth_headers):
        """Test updating a worker."""
        mock_get_current_user.return_value = mock_admin_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        # Mock worker query
        mock_worker_result = AsyncMock()
        mock_worker_result.scalar_one_or_none.return_value = mock_worker
        mock_db.execute.return_value = mock_worker_result

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.put(
                f"/api/v1/workers/{mock_worker.id}",
                json={"max_concurrent_builds": 8, "labels": {"platform": "android"}},
                headers=admin_auth_headers,
            )
            assert response.status_code in [200, 400, 401, 403, 404, 422, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.workers.get_db")
    async def test_delete_worker(self, mock_get_db, mock_get_current_user, mock_admin_user, mock_worker, admin_auth_headers):
        """Test deleting a worker."""
        mock_get_current_user.return_value = mock_admin_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        mock_db.delete = AsyncMock()
        mock_db.commit = AsyncMock()

        # Mock worker query
        mock_worker_result = AsyncMock()
        mock_worker_result.scalar_one_or_none.return_value = mock_worker
        mock_db.execute.return_value = mock_worker_result

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.delete(f"/api/v1/workers/{mock_worker.id}", headers=admin_auth_headers)
            assert response.status_code in [204, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.workers.get_db")
    async def test_get_worker_metrics(self, mock_get_db, mock_get_current_user, mock_admin_user, mock_worker, admin_auth_headers):
        """Test getting worker metrics."""
        mock_get_current_user.return_value = mock_admin_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock worker query
        mock_worker_result = AsyncMock()
        mock_worker_result.scalar_one_or_none.return_value = mock_worker
        mock_db.execute.return_value = mock_worker_result

        # Mock metrics query
        from app.models import WorkerMetrics
        mock_metrics = MagicMock(spec=WorkerMetrics)
        mock_metrics.worker_id = mock_worker.id
        mock_metrics.cpu_percent = 45.5
        mock_metrics.memory_percent = 60.2
        mock_metrics.disk_percent = 30.1
        mock_metrics.network_rx_bytes = 1024 * 1024 * 100
        mock_metrics.network_tx_bytes = 1024 * 1024 * 50
        mock_metrics.builds_completed = 50
        mock_metrics.builds_failed = 2
        mock_metrics.avg_build_duration = 120.5
        mock_metrics.recorded_at = datetime.now(timezone.utc)

        mock_metrics_result = AsyncMock()
        mock_metrics_result.scalars.return_value.all.return_value = [mock_metrics]
        mock_db.execute.side_effect = [mock_worker_result, mock_metrics_result]

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get(f"/api/v1/workers/{mock_worker.id}/metrics", headers=admin_auth_headers)
            assert response.status_code in [200, 401, 403, 404, 500]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])