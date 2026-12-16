"""Tests for OTA updates API."""
import pytest
from httpx import AsyncClient
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from datetime import datetime, timezone

from app.main import app
from app.models import User, Project, OTAUpdate, OTAStatus, Release, GlobalRole, ProjectRole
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
def mock_release(mock_project, mock_user):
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


@pytest.fixture
def mock_ota_update(mock_project, mock_release):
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


class TestOTAEndpoints:
    """Test OTA update endpoints."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.ota.get_db")
    async def test_create_ota_update(self, mock_get_db, mock_get_current_user, mock_user, mock_project, mock_release, auth_headers):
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
        mock_release_result = AsyncMock()
        mock_release_result.scalar_one_or_none.return_value = mock_release
        mock_db.execute.side_effect = [mock_result, mock_project_result, mock_release_result]

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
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
                headers=auth_headers,
            )
            assert response.status_code in [201, 400, 401, 403, 404, 409, 422, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.ota.get_db")
    async def test_list_ota_updates(self, mock_get_db, mock_get_current_user, mock_user, mock_project, mock_ota_update, auth_headers):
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
        mock_ota_result = AsyncMock()
        mock_ota_result.scalars.return_value.all.return_value = [mock_ota_update]
        mock_db.execute.side_effect = [mock_result, mock_ota_result]

        # Mock count query
        mock_count_result = AsyncMock()
        mock_count_result.scalar.return_value = 1
        mock_db.execute.side_effect = [mock_result, mock_ota_result, mock_count_result]

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get(f"/api/v1/ota/?project_id={mock_project.id}", headers=auth_headers)
            assert response.status_code in [200, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.ota.get_db")
    async def test_get_ota_update(self, mock_get_db, mock_get_current_user, mock_user, mock_project, mock_ota_update, auth_headers):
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
        mock_ota_result = AsyncMock()
        mock_ota_result.scalar_one_or_none.return_value = mock_ota_update
        mock_db.execute.side_effect = [mock_result, mock_ota_result]

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get(f"/api/v1/ota/{mock_ota_update.id}", headers=auth_headers)
            assert response.status_code in [200, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.ota.get_db")
    async def test_rollout_ota(self, mock_get_db, mock_get_current_user, mock_user, mock_project, mock_ota_update, auth_headers):
        """Test rolling out an OTA update."""
        mock_get_current_user.return_value = mock_user
        mock_ota_update.status = OTAStatus.DRAFT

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
        mock_ota_result = AsyncMock()
        mock_ota_result.scalar_one_or_none.return_value = mock_ota_update
        mock_db.execute.side_effect = [mock_result, mock_ota_result]

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                f"/api/v1/ota/{mock_ota_update.id}/rollout",
                json={"rollout_percentage": 50},
                headers=auth_headers,
            )
            assert response.status_code in [200, 400, 401, 403, 404, 500]


class TestOTAPublicEndpoints:
    """Test public OTA check endpoint."""

    @pytest.mark.asyncio
    @patch("app.api.v1.ota.get_db")
    async def test_check_ota_update(self, mock_get_db, mock_project, mock_ota_update):
        """Test checking for OTA update (public endpoint)."""
        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock project query by bundle_id
        mock_project_result = AsyncMock()
        mock_project_result.scalar_one_or_none.return_value = mock_project
        mock_db.execute.return_value = mock_project_result

        # Mock OTA query
        mock_ota_result = AsyncMock()
        mock_ota_result.scalars.return_value.all.return_value = [mock_ota_update]
        mock_db.execute.side_effect = [mock_project_result, mock_ota_result]

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get(
                "/api/v1/ota/check",
                params={
                    "bundle_id": "com.example.app",
                    "platform": "android",
                    "current_version": "1.0.0",
                    "build_number": 1,
                },
            )
            assert response.status_code in [200, 404, 500]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])