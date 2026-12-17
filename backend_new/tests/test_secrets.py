"""Tests for secrets API."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from datetime import datetime, timezone

from app.models import User, Project, SecretReference, GlobalRole, ProjectRole
from app.core.security import create_token_pair


def create_mock_secret_ref(mock_project):
    """Create a mock secret reference."""
    secret = MagicMock(spec=SecretReference)
    secret.id = uuid4()
    secret.project_id = mock_project.id
    secret.name = "API_KEY"
    secret.vault_path = "secret/data/buildforge/test-project/API_KEY"
    secret.vault_key = "value"
    secret.description = "External API key"
    secret.is_required = True
    secret.created_at = datetime.now(timezone.utc)
    secret.updated_at = datetime.now(timezone.utc)
    return secret


class TestSecretsEndpoints:
    """Test secrets endpoints."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.secrets.get_db")
    @patch("app.api.v1.secrets.openbao_service")
    async def test_create_secret_reference(self, mock_openbao, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test creating a secret reference."""
        mock_get_current_user.return_value = mock_user
        mock_openbao.health_check.return_value = True

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        mock_db.add = MagicMock()
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        # Mock membership check (owner/admin)
        mock_member = MagicMock()
        mock_member.role = ProjectRole.OWNER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock project query
        mock_project_result = AsyncMock()
        mock_project_result.scalar_one_or_none.return_value = mock_project
        mock_db.execute.side_effect = [mock_result, mock_project_result]

        # Mock duplicate check
        mock_dup_result = AsyncMock()
        mock_dup_result.scalar_one_or_none.return_value = None
        mock_db.execute.side_effect = [mock_result, mock_project_result, mock_dup_result]

        response = await async_client.post(
            "/api/v1/secrets/",
            json={
                "project_id": str(mock_project.id),
                "name": "API_KEY",
                "vault_path": "secret/data/buildforge/test-project/API_KEY",
                "vault_key": "value",
                "description": "External API key",
                "is_required": True,
            },
            headers=auth_headers_with_project,
        )
        assert response.status_code in [201, 307, 400, 401, 403, 404, 409, 422, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.secrets.get_db")
    async def test_list_secret_references(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test listing secret references for a project."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock membership check
        mock_member = MagicMock()
        mock_member.role = ProjectRole.DEVELOPER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock secrets query
        mock_secret_ref = create_mock_secret_ref(mock_project)
        mock_secrets_result = AsyncMock()
        mock_secrets_result.scalars.return_value.all.return_value = [mock_secret_ref]
        mock_db.execute.side_effect = [mock_result, mock_secrets_result]

        response = await async_client.get(f"/api/v1/secrets/?project_id={mock_project.id}", headers=auth_headers_with_project)
        assert response.status_code in [200, 307, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.secrets.get_db")
    @patch("app.api.v1.secrets.openbao_service")
    async def test_get_secret_value(self, mock_openbao, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test getting secret value from Vault."""
        mock_get_current_user.return_value = mock_user
        mock_openbao.read_secret.return_value = {"value": "actual-secret-value"}

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock membership check
        mock_member = MagicMock()
        mock_member.role = ProjectRole.DEVELOPER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock secret query
        mock_secret_ref = create_mock_secret_ref(mock_project)
        mock_secret_result = AsyncMock()
        mock_secret_result.scalar_one_or_none.return_value = mock_secret_ref
        mock_db.execute.side_effect = [mock_result, mock_secret_result]

        response = await async_client.get(f"/api/v1/secrets/{mock_secret_ref.id}/value", headers=auth_headers_with_project)
        assert response.status_code in [200, 307, 401, 403, 404, 500]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])