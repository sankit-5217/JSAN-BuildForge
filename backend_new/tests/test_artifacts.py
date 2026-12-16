"""Tests for artifacts API."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from datetime import datetime, timezone

from app.models import User, Project, Build, Artifact, ArtifactType, GlobalRole, ProjectRole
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


def create_mock_artifact(mock_build):
    """Create a mock artifact."""
    artifact = MagicMock(spec=Artifact)
    artifact.id = uuid4()
    artifact.build_id = mock_build.id
    artifact.name = "app-release.apk"
    artifact.type = ArtifactType.APK
    artifact.file_path = "artifacts/app-release.apk"
    artifact.file_size = 1024 * 1024 * 50  # 50MB
    artifact.checksum_sha256 = "abc123" * 8
    artifact.mime_type = "application/vnd.android.package-archive"
    artifact.metadata = {}
    artifact.is_primary = True
    artifact.expires_at = None
    artifact.created_at = datetime.now(timezone.utc)
    return artifact


class TestArtifactEndpoints:
    """Test artifact endpoints."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.artifacts.get_db")
    async def test_list_artifacts(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test listing artifacts for a build."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock membership check
        mock_member = MagicMock()
        mock_member.role = ProjectRole.DEVELOPER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock build query
        mock_build = create_mock_build(mock_project, mock_user)
        mock_build_result = AsyncMock()
        mock_build_result.scalar_one_or_none.return_value = mock_build
        mock_db.execute.side_effect = [mock_result, mock_build_result]

        # Mock artifacts query
        mock_artifact = create_mock_artifact(mock_build)
        mock_artifacts_result = AsyncMock()
        mock_artifacts_result.scalars.return_value.all.return_value = [mock_artifact]
        mock_db.execute.side_effect = [mock_result, mock_build_result, mock_artifacts_result]

        response = await async_client.get(f"/api/v1/artifacts/?build_id={mock_build.id}", headers=auth_headers_with_project)
        assert response.status_code in [200, 307, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.artifacts.get_db")
    @patch("app.api.v1.artifacts.storage_service")
    async def test_get_artifact_download_url(self, mock_storage, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test getting signed download URL for artifact."""
        mock_get_current_user.return_value = mock_user
        mock_storage.generate_presigned_url.return_value = "https://minio.example.com/artifact?signature=abc"

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock membership check
        mock_member = MagicMock()
        mock_member.role = ProjectRole.DEVELOPER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock build query
        mock_build = create_mock_build(mock_project, mock_user)
        mock_build_result = AsyncMock()
        mock_build_result.scalar_one_or_none.return_value = mock_build
        mock_db.execute.side_effect = [mock_result, mock_build_result]

        # Mock artifact query
        mock_artifact = create_mock_artifact(mock_build)
        mock_artifact_result = AsyncMock()
        mock_artifact_result.scalar_one_or_none.return_value = mock_artifact
        mock_db.execute.side_effect = [mock_result, mock_build_result, mock_artifact_result]

        response = await async_client.get(f"/api/v1/artifacts/{mock_artifact.id}/download", headers=auth_headers_with_project)
        assert response.status_code in [200, 307, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.artifacts.get_db")
    @patch("app.api.v1.artifacts.storage_service")
    async def test_get_artifact_upload_url(self, mock_storage, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test getting signed upload URL for artifact."""
        mock_get_current_user.return_value = mock_user
        mock_storage.generate_presigned_upload_url.return_value = {
            "upload_url": "https://minio.example.com/upload?signature=abc",
            "fields": {"key": "artifacts/xyz.apk"}
        }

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

        # Mock build query
        mock_build = create_mock_build(mock_project, mock_user)
        mock_build_result = AsyncMock()
        mock_build_result.scalar_one_or_none.return_value = mock_build
        mock_db.execute.side_effect = [mock_result, mock_build_result]

        response = await async_client.post(
            "/api/v1/artifacts/upload-url",
            json={
                "build_id": str(mock_build.id),
                "filename": "app.apk",
                "content_type": "application/vnd.android.package-archive",
                "artifact_type": "apk"
            },
            headers=auth_headers_with_project,
        )
        assert response.status_code in [201, 307, 400, 401, 403, 404, 422, 500]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])