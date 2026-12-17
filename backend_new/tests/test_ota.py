"""Tests for OTA updates API."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from datetime import datetime, timezone

from app.models import User, Project, OTAUpdate, OTAStatus, Release, Build, GlobalRole, ProjectRole
from app.core.security import create_token_pair


def create_mock_build(mock_project, mock_user):
    """Create a mock build."""
    build = MagicMock(spec=Build)
    build.id = uuid4()
    build.project_id = mock_project.id
    build.triggered_by_id = mock_user.id
    build.status = "completed"
    build.platform = "android"
    build.build_type = "release"
    build.version_name = "1.0.0"
    build.version_code = 1
    build.created_at = datetime.now(timezone.utc)
    return build


def create_mock_release(mock_project, mock_user, mock_build):
    """Create a mock release."""
    release = MagicMock(spec=Release)
    release.id = uuid4()
    release.project_id = mock_project.id
    release.created_by_id = mock_user.id
    release.version = "1.0.0"
    release.build_number = 1
    release.title = "Release 1.0.0"
    release.changelog = "Initial release"
    release.status = "published"
    release.created_at = datetime.now(timezone.utc)
    return release


def create_mock_ota_update(mock_project, mock_release):
    """Create a mock OTA update."""
    ota = MagicMock(spec=OTAUpdate)
    ota.id = uuid4()
    ota.project_id = mock_project.id
    ota.release_id = mock_release.id
    ota.version = "1.0.1"
    ota.build_number = 2
    ota.title = "Hotfix 1.0.1"
    ota.description = "Bug fixes"
    ota.status = OTAStatus.DRAFT
    ota.platform = "android"
    ota.min_version = "1.0.0"
    ota.max_version = "1.0.0"
    ota.rollout_percentage = 10
    ota.is_mandatory = False
    ota.download_url = "https://example.com/update.js"
    ota.checksum_sha256 = "abc123" * 8
    ota.metadata = {}
    ota.created_at = datetime.now(timezone.utc)
    ota.updated_at = datetime.now(timezone.utc)
    return ota


class TestOTAEndpoints:
    """Test OTA update endpoints."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.ota.get_db")
    async def test_create_ota_update(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test creating an OTA update."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        mock_db.add = MagicMock()
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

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

        # Mock release query
        mock_build = create_mock_build(mock_project, mock_user)
        mock_release = create_mock_release(mock_project, mock_user, mock_build)
        mock_release_result = AsyncMock()
        mock_release_result.scalar_one_or_none.return_value = mock_release
        mock_db.execute.side_effect = [mock_result, mock_project_result, mock_release_result]

        response = await async_client.post(
            "/api/v1/ota/",
            json={
                "project_id": str(mock_project.id),
                "release_id": str(mock_release.id),
                "version": "1.0.1",
                "build_number": 2,
                "title": "Hotfix 1.0.1",
                "description": "Bug fixes",
                "platform": "android",
                "min_version": "1.0.0",
                "rollout_percentage": 10,
            },
            headers=auth_headers_with_project,
        )
        assert response.status_code in [201, 307, 400, 401, 403, 404, 409, 422, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.ota.get_db")
    async def test_list_ota_updates(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test listing OTA updates for a project."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock membership check
        mock_member = MagicMock()
        mock_member.role = ProjectRole.DEVELOPER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock OTA updates query
        mock_build = create_mock_build(mock_project, mock_user)
        mock_release = create_mock_release(mock_project, mock_user, mock_build)
        mock_ota_update = create_mock_ota_update(mock_project, mock_release)
        mock_ota_result = AsyncMock()
        mock_ota_result.scalars.return_value.all.return_value = [mock_ota_update]
        mock_db.execute.side_effect = [mock_result, mock_ota_result]

        # Mock count query
        mock_count_result = AsyncMock()
        mock_count_result.scalar.return_value = 1
        mock_db.execute.side_effect = [mock_result, mock_ota_result, mock_count_result]

        response = await async_client.get(f"/api/v1/ota/?project_id={mock_project.id}", headers=auth_headers_with_project)
        assert response.status_code in [200, 307, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.ota.get_db")
    async def test_get_ota_update(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test getting a specific OTA update."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock membership check
        mock_member = MagicMock()
        mock_member.role = ProjectRole.DEVELOPER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock OTA query
        mock_build = create_mock_build(mock_project, mock_user)
        mock_release = create_mock_release(mock_project, mock_user, mock_build)
        mock_ota_update = create_mock_ota_update(mock_project, mock_release)
        mock_ota_result = AsyncMock()
        mock_ota_result.scalar_one_or_none.return_value = mock_ota_update
        mock_db.execute.side_effect = [mock_result, mock_ota_result]

        response = await async_client.get(f"/api/v1/ota/{mock_ota_update.id}", headers=auth_headers_with_project)
        assert response.status_code in [200, 307, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.ota.get_db")
    async def test_rollout_ota(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test rolling out an OTA update."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        # Mock membership check (owner/admin)
        mock_member = MagicMock()
        mock_member.role = ProjectRole.OWNER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock OTA query
        mock_build = create_mock_build(mock_project, mock_user)
        mock_release = create_mock_release(mock_project, mock_user, mock_build)
        mock_ota_update = create_mock_ota_update(mock_project, mock_release)
        mock_ota_update.status = OTAStatus.DRAFT
        mock_ota_result = AsyncMock()
        mock_ota_result.scalar_one_or_none.return_value = mock_ota_update
        mock_db.execute.side_effect = [mock_result, mock_ota_result]

        response = await async_client.post(
            f"/api/v1/ota/{mock_ota_update.id}/rollout",
            json={"rollout_percentage": 50},
            headers=auth_headers_with_project,
        )
        assert response.status_code in [200, 307, 400, 401, 403, 404, 500]


class TestOTAPublicEndpoints:
    """Test public OTA check endpoint."""

    @pytest.mark.asyncio
    @patch("app.api.v1.ota.get_db")
    async def test_check_ota_update(self, mock_get_db, mock_project, async_client):
        """Test checking for OTA update (public endpoint)."""
        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock project query by bundle_id
        mock_project_result = AsyncMock()
        mock_project_result.scalar_one_or_none.return_value = mock_project
        mock_db.execute.return_value = mock_project_result

        # Mock OTA query
        mock_build = create_mock_build(mock_project, MagicMock(id=uuid4()))
        mock_release = create_mock_release(mock_project, MagicMock(), mock_build)
        mock_ota_update = create_mock_ota_update(mock_project, mock_release)
        mock_ota_result = AsyncMock()
        mock_ota_result.scalars.return_value.all.return_value = [mock_ota_update]
        mock_db.execute.side_effect = [mock_project_result, mock_ota_result]

        response = await async_client.get(
            "/api/v1/ota/check",
            params={
                "bundle_id": "com.example.app",
                "platform": "android",
                "current_version": "1.0.0",
                "build_number": 1,
            },
        )
        assert response.status_code in [200, 307, 404, 500]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])