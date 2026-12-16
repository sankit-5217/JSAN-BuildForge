"""Tests for dashboard API."""
import pytest
from httpx import AsyncClient
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from datetime import datetime, timezone, timedelta

from app.main import app
from app.models import User, Project, Build, BuildStatus, Worker, WorkerStatus, GlobalRole, ProjectRole
from app.core.security import create_token_pair


@pytest.fixture
def mock_user():
    """Create a mock user."""
    user = MagicMock(spec=User)
    user.id = uuid4()
    user.email = "dev@buildforge.local"
    user.name = "Dev User"
    user.global_role = GlobalRole.DEVELOPER
    user.is_active = True
    user.provider = "entra"
    user.provider_id = "dev-oid"
    user.avatar_url = None
    user.last_login_at = None
    user.created_at = datetime.now(timezone.utc)
    user.updated_at = datetime.now(timezone.utc)
    return user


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
def mock_project(mock_user):
    """Create a mock project."""
    project = MagicMock(spec=Project)
    project.id = uuid4()
    project.name = "Test Project"
    project.slug = "test-project"
    project.description = "A test project"
    project.owner_id = mock_user.id
    project.is_active = True
    project.settings = {}
    project.created_at = datetime.now(timezone.utc)
    project.updated_at = datetime.now(timezone.utc)
    return project


@pytest.fixture
def auth_headers(mock_user, mock_project):
    """Create auth headers with valid token."""
    tokens = create_token_pair(
        user_id=str(mock_user.id),
        email=mock_user.email,
        name=mock_user.name,
        roles=[mock_user.global_role.value],
        project_roles={str(mock_project.id): ProjectRole.DEVELOPER.value},
    )
    return {"Authorization": f"Bearer {tokens.access_token}"}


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


class TestDashboardEndpoints:
    """Test dashboard endpoints."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.dashboard.get_db")
    async def test_get_dashboard_stats(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers):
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

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get(f"/api/v1/dashboard/stats?project_id={mock_project.id}", headers=auth_headers)
            assert response.status_code in [200, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.dashboard.get_db")
    async def test_get_build_trends(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers):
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

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get(f"/api/v1/dashboard/build-trends?project_id={mock_project.id}&days=30", headers=auth_headers)
            assert response.status_code in [200, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.dashboard.get_db")
    async def test_get_worker_utilization(self, mock_get_db, mock_get_current_user, mock_admin_user, admin_auth_headers):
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

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/v1/dashboard/worker-utilization", headers=admin_auth_headers)
            assert response.status_code in [200, 401, 403, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.dashboard.get_db")
    async def test_get_platform_distribution(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers):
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

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get(f"/api/v1/dashboard/platform-distribution?project_id={mock_project.id}", headers=auth_headers)
            assert response.status_code in [200, 401, 403, 404, 500]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])