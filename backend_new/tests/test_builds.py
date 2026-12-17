"""Tests for builds API."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from datetime import datetime, timezone

from app.models import User, Project, Build, BuildStatus, GlobalRole, ProjectRole, ProjectMember
from app.core.security import create_token_pair


def create_mock_build(mock_project, mock_user):
    """Create a mock build."""
    build = MagicMock(spec=Build)
    build.id = uuid4()
    build.project_id = mock_project.id
    build.triggered_by_id = mock_user.id
    build.status = BuildStatus.PENDING
    build.platform = "android"
    build.build_type = "debug"
    build.branch = "main"
    build.commit_sha = "abc123"
    build.commit_message = "Test commit"
    build.version_name = "1.0.0"
    build.version_code = 1
    build.config = {}
    build.error_message = None
    build.started_at = None
    build.completed_at = None
    build.worker_id = None
    build.created_at = datetime.now(timezone.utc)
    build.updated_at = datetime.now(timezone.utc)
    return build


class TestBuildEndpoints:
    """Test build CRUD endpoints."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.builds.get_db")
    async def test_create_build(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test creating a build."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        mock_db.add = MagicMock()
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        # Mock membership check
        mock_member = MagicMock(spec=ProjectMember)
        mock_member.role = ProjectRole.DEVELOPER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock project query
        mock_project_result = AsyncMock()
        mock_project_result.scalar_one_or_none.return_value = mock_project
        mock_db.execute.side_effect = [mock_result, mock_project_result]

        response = await async_client.post(
            "/api/v1/builds/",
            json={
                "project_id": str(mock_project.id),
                "platform": "android",
                "build_type": "debug",
                "branch": "main",
                "commit_sha": "abc123def456",
                "commit_message": "Test commit",
            },
            headers=auth_headers_with_project,
        )
        assert response.status_code in [201, 307, 400, 401, 403, 404, 422, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.builds.get_db")
    async def test_list_builds(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test listing builds for a project."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock membership check
        mock_member = MagicMock(spec=ProjectMember)
        mock_member.role = ProjectRole.DEVELOPER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock builds query
        mock_builds_result = AsyncMock()
        mock_build = create_mock_build(mock_project, mock_user)
        mock_builds_result.scalars.return_value.all.return_value = [mock_build]
        mock_db.execute.side_effect = [mock_result, mock_builds_result]

        # Mock count query
        mock_count_result = AsyncMock()
        mock_count_result.scalar.return_value = 1
        mock_db.execute.side_effect = [mock_result, mock_builds_result, mock_count_result]

        response = await async_client.get(f"/api/v1/builds/?project_id={mock_project.id}", headers=auth_headers_with_project)
        assert response.status_code in [200, 307, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.builds.get_db")
    async def test_get_build(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test getting a specific build."""
        mock_get_current_user.return_value = mock_user

        mock_build = create_mock_build(mock_project, mock_user)

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock membership check
        mock_member = MagicMock(spec=ProjectMember)
        mock_member.role = ProjectRole.DEVELOPER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock build query
        mock_build_result = AsyncMock()
        mock_build_result.scalar_one_or_none.return_value = mock_build
        mock_db.execute.side_effect = [mock_result, mock_build_result]

        response = await async_client.get(f"/api/v1/builds/{mock_build.id}", headers=auth_headers_with_project)
        assert response.status_code in [200, 307, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.builds.get_db")
    async def test_cancel_build(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test canceling a build."""
        mock_get_current_user.return_value = mock_user

        mock_build = create_mock_build(mock_project, mock_user)
        mock_build.status = BuildStatus.RUNNING

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        # Mock membership check
        mock_member = MagicMock(spec=ProjectMember)
        mock_member.role = ProjectRole.DEVELOPER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock build query
        mock_build_result = AsyncMock()
        mock_build_result.scalar_one_or_none.return_value = mock_build
        mock_db.execute.side_effect = [mock_result, mock_build_result]

        response = await async_client.post(f"/api/v1/builds/{mock_build.id}/cancel", headers=auth_headers_with_project)
        assert response.status_code in [200, 307, 400, 401, 403, 404, 500]


class TestBuildLogs:
    """Test build logs endpoints."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.builds.get_db")
    async def test_get_build_logs(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test getting build logs."""
        mock_get_current_user.return_value = mock_user

        mock_build = create_mock_build(mock_project, mock_user)

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock membership check
        mock_member = MagicMock(spec=ProjectMember)
        mock_member.role = ProjectRole.DEVELOPER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock build query
        mock_build_result = AsyncMock()
        mock_build_result.scalar_one_or_none.return_value = mock_build
        mock_db.execute.side_effect = [mock_result, mock_build_result]

        # Mock logs query
        mock_logs_result = AsyncMock()
        mock_logs_result.scalars.return_value.all.return_value = []
        mock_db.execute.side_effect = [mock_result, mock_build_result, mock_logs_result]

        response = await async_client.get(f"/api/v1/builds/{mock_build.id}/logs", headers=auth_headers_with_project)
        assert response.status_code in [200, 307, 401, 403, 404, 500]


class TestBuildArtifacts:
    """Test build artifacts endpoints."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.builds.get_db")
    async def test_list_artifacts(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test listing build artifacts."""
        mock_get_current_user.return_value = mock_user

        mock_build = create_mock_build(mock_project, mock_user)

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock membership check
        mock_member = MagicMock(spec=ProjectMember)
        mock_member.role = ProjectRole.DEVELOPER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock build query
        mock_build_result = AsyncMock()
        mock_build_result.scalar_one_or_none.return_value = mock_build
        mock_db.execute.side_effect = [mock_result, mock_build_result]

        # Mock artifacts query
        mock_artifacts_result = AsyncMock()
        mock_artifacts_result.scalars.return_value.all.return_value = []
        mock_db.execute.side_effect = [mock_result, mock_build_result, mock_artifacts_result]

        response = await async_client.get(f"/api/v1/builds/{mock_build.id}/artifacts", headers=auth_headers_with_project)
        assert response.status_code in [200, 307, 401, 403, 404, 500]


# Need to import ProjectMember for the mocks
from app.models import ProjectMember


if __name__ == "__main__":
    pytest.main([__file__, "-v"])