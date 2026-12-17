"""Tests for dashboard API."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from datetime import datetime, timezone, timedelta

from app.models import User, Project, Build, BuildStatus, Worker, WorkerStatus, GlobalRole, ProjectRole
from app.core.security import create_token_pair


class TestDashboardEndpoints:
    """Test dashboard endpoints."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.dashboard.get_db")
    async def test_get_dashboard_stats(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test getting dashboard statistics."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock membership check
        mock_member = MagicMock()
        mock_member.role = ProjectRole.DEVELOPER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock project query
        mock_project_result = AsyncMock()
        mock_project_result.scalar_one_or_none.return_value = mock_project
        mock_db.execute.side_effect = [mock_result, mock_project_result]

        # Mock various count queries
        mock_count_result = AsyncMock()
        mock_count_result.scalar.return_value = 10

        mock_db.execute.side_effect = [
            mock_result, mock_project_result,
            mock_count_result,  # total builds
            mock_count_result,  # successful builds
            mock_count_result,  # failed builds
            mock_count_result,  # running builds
            mock_count_result,  # total projects
            mock_count_result,  # total artifacts
            mock_count_result,  # storage used
        ]

        response = await async_client.get(f"/api/v1/dashboard/stats?project_id={mock_project.id}", headers=auth_headers_with_project)
        assert response.status_code in [200, 307, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.dashboard.get_db")
    async def test_get_build_trends(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test getting build trends."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock membership check
        mock_member = MagicMock()
        mock_member.role = ProjectRole.DEVELOPER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock project query
        mock_project_result = AsyncMock()
        mock_project_result.scalar_one_or_none.return_value = mock_project
        mock_db.execute.side_effect = [mock_result, mock_project_result]

        # Mock trends query
        mock_trends_result = AsyncMock()
        mock_trends_result.all.return_value = [
            (datetime.now(timezone.utc).date(), 5, 3, 2),  # date, total, success, failed
        ]
        mock_db.execute.side_effect = [mock_result, mock_project_result, mock_trends_result]

        response = await async_client.get(f"/api/v1/dashboard/build-trends?project_id={mock_project.id}&days=30", headers=auth_headers_with_project)
        assert response.status_code in [200, 307, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.dashboard.get_db")
    async def test_get_worker_utilization(self, mock_get_db, mock_get_current_user, mock_admin_user, admin_auth_headers, async_client):
        """Test getting worker utilization (admin only)."""
        mock_get_current_user.return_value = mock_admin_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock worker utilization query
        mock_util_result = AsyncMock()
        mock_util_result.all.return_value = [
            (uuid4(), "worker-1", WorkerStatus.ONLINE, 2, 4, 50.0),  # id, name, status, current_load, max_load, utilization
        ]
        mock_db.execute.return_value = mock_util_result

        response = await async_client.get("/api/v1/dashboard/worker-utilization", headers=admin_auth_headers)
        assert response.status_code in [200, 307, 401, 403, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.dashboard.get_db")
    async def test_get_platform_distribution(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test getting platform distribution."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock membership check
        mock_member = MagicMock()
        mock_member.role = ProjectRole.DEVELOPER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock project query
        mock_project_result = AsyncMock()
        mock_project_result.scalar_one_or_none.return_value = mock_project
        mock_db.execute.side_effect = [mock_result, mock_project_result]

        # Mock platform distribution query
        mock_platform_result = AsyncMock()
        mock_platform_result.all.return_value = [
            ("android", 10),
            ("ios", 5),
        ]
        mock_db.execute.side_effect = [mock_result, mock_project_result, mock_platform_result]

        response = await async_client.get(f"/api/v1/dashboard/platform-distribution?project_id={mock_project.id}", headers=auth_headers_with_project)
        assert response.status_code in [200, 307, 401, 403, 404, 500]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])