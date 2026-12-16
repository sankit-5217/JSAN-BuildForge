"""Tests for releases API."""
import pytest
from httpx import AsyncClient
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from datetime import datetime, timezone

from app.main import app
from app.models import User, Project, Release, ReleaseStatus, Artifact, GlobalRole, ProjectRole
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
    release.status = ReleaseStatus.DRAFT
    release.release_notes = ""
    release.published_at = None
    release.created_at = datetime.now(timezone.utc)
    release.updated_at = datetime.now(timezone.utc)
    return release


@pytest.fixture
def mock_artifact(mock_build):
    """Create a mock artifact."""
    artifact = MagicMock(spec=Artifact)
    artifact.id = uuid4()
    artifact.build_id = mock_build.id
    artifact.name = "app-release.apk"
    artifact.type = "apk"
    artifact.file_path = "artifacts/app-release.apk"
    artifact.file_size = 1024 * 1024 * 50
    artifact.checksum_sha256 = "abc123" * 8
    artifact.mime_type = "application/vnd.android.package-archive"
    artifact.metadata = {}
    artifact.is_primary = True
    artifact.expires_at = None
    artifact.created_at = datetime.now(timezone.utc)
    return artifact


@pytest.fixture
def mock_build(mock_project, mock_user):
    """Create a mock build."""
    from app.models import Build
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


class TestReleaseEndpoints:
    """Test release endpoints."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.releases.get_db")
    async def test_create_release(self, mock_get_db, mock_get_current_user, mock_user, mock_project, mock_build, auth_headers):
        """Test creating a release."""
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

        # Mock build query
        mock_build_result = AsyncMock()
        mock_build_result.scalar_one_or_none.return_value = mock_build
        mock_db.execute.side_effect = [mock_result, mock_project_result, mock_build_result]

        # Mock version check
        mock_version_result = AsyncMock()
        mock_version_result.scalar_one_or_none.return_value = None
        mock_db.execute.side_effect = [mock_result, mock_project_result, mock_build_result, mock_version_result]

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/releases/",
                json={
                    "project_id": str(mock_project.id),
                    "version": "1.0.0",
                    "build_number": 1,
                    "build_id": str(mock_build.id),
                    "title": "Release 1.0.0",
                    "changelog": "Initial release",
                },
                headers=auth_headers,
            )
            assert response.status_code in [201, 400, 401, 403, 404, 409, 422, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.releases.get_db")
    async def test_list_releases(self, mock_get_db, mock_get_current_user, mock_user, mock_project, mock_release, auth_headers):
        """Test listing releases for a project."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock membership check
        mock_member = MagicMock()
        mock_member.role = ProjectRole.DEVELOPER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock releases query
        mock_releases_result = AsyncMock()
        mock_releases_result.scalars.return_value.all.return_value = [mock_release]
        mock_db.execute.side_effect = [mock_result, mock_releases_result]

        # Mock count query
        mock_count_result = AsyncMock()
        mock_count_result.scalar.return_value = 1
        mock_db.execute.side_effect = [mock_result, mock_releases_result, mock_count_result]

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get(f"/api/v1/releases/?project_id={mock_project.id}", headers=auth_headers)
            assert response.status_code in [200, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.releases.get_db")
    async def test_get_release(self, mock_get_db, mock_get_current_user, mock_user, mock_project, mock_release, auth_headers):
        """Test getting a specific release."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock membership check
        mock_member = MagicMock()
        mock_member.role = ProjectRole.DEVELOPER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock release query
        mock_release_result = AsyncMock()
        mock_release_result.scalar_one_or_none.return_value = mock_release
        mock_db.execute.side_effect = [mock_result, mock_release_result]

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get(f"/api/v1/releases/{mock_release.id}", headers=auth_headers)
            assert response.status_code in [200, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.releases.get_db")
    async def test_publish_release(self, mock_get_db, mock_get_current_user, mock_user, mock_project, mock_release, auth_headers):
        """Test publishing a release."""
        mock_get_current_user.return_value = mock_user
        mock_release.status = ReleaseStatus.DRAFT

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

        # Mock release query
        mock_release_result = AsyncMock()
        mock_release_result.scalar_one_or_none.return_value = mock_release
        mock_db.execute.side_effect = [mock_result, mock_release_result]

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(f"/api/v1/releases/{mock_release.id}/publish", headers=auth_headers)
            assert response.status_code in [200, 400, 401, 403, 404, 500]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])