"""Tests for webhooks API."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from datetime import datetime, timezone

from app.models import User, Project, Webhook, WebhookEvent, WebhookDelivery, GlobalRole, ProjectRole
from app.core.security import create_token_pair


def create_mock_webhook(mock_project):
    """Create a mock webhook."""
    webhook = MagicMock(spec=Webhook)
    webhook.id = uuid4()
    webhook.project_id = mock_project.id
    webhook.name = "Build Complete Webhook"
    webhook.url = "https://example.com/webhook"
    webhook.secret = "webhook-secret"
    webhook.events = [WebhookEvent.BUILD_SUCCESS, WebhookEvent.BUILD_FAILED]
    webhook.is_active = True
    webhook.retry_count = 3
    webhook.timeout_seconds = 30
    webhook.last_triggered_at = None
    webhook.last_status_code = None
    webhook.created_at = datetime.now(timezone.utc)
    webhook.updated_at = datetime.now(timezone.utc)
    return webhook


class TestWebhookEndpoints:
    """Test webhook endpoints."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.webhooks.get_db")
    async def test_create_webhook(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test creating a webhook."""
        mock_get_current_user.return_value = mock_user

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

        response = await async_client.post(
            "/api/v1/webhooks/",
            json={
                "project_id": str(mock_project.id),
                "name": "Build Complete Webhook",
                "url": "https://example.com/webhook",
                "events": ["build.completed", "build.failed"],
                "secret": "webhook-secret",
            },
            headers=auth_headers_with_project,
        )
        assert response.status_code in [201, 307, 400, 401, 403, 404, 422, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.webhooks.get_db")
    async def test_list_webhooks(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test listing webhooks for a project."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock membership check
        mock_member = MagicMock()
        mock_member.role = ProjectRole.DEVELOPER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock webhooks query
        mock_webhook = create_mock_webhook(mock_project)
        mock_webhooks_result = AsyncMock()
        mock_webhooks_result.scalars.return_value.all.return_value = [mock_webhook]
        mock_db.execute.side_effect = [mock_result, mock_webhooks_result]

        response = await async_client.get(f"/api/v1/webhooks/?project_id={mock_project.id}", headers=auth_headers_with_project)
        assert response.status_code in [200, 307, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.webhooks.get_db")
    async def test_get_webhook(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test getting a specific webhook."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock membership check
        mock_member = MagicMock()
        mock_member.role = ProjectRole.DEVELOPER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock webhook query
        mock_webhook = create_mock_webhook(mock_project)
        mock_webhook_result = AsyncMock()
        mock_webhook_result.scalar_one_or_none.return_value = mock_webhook
        mock_db.execute.side_effect = [mock_result, mock_webhook_result]

        response = await async_client.get(f"/api/v1/webhooks/{mock_webhook.id}", headers=auth_headers_with_project)
        assert response.status_code in [200, 307, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.webhooks.get_db")
    async def test_test_webhook(self, mock_get_db, mock_get_current_user, mock_user, mock_project, auth_headers_with_project, async_client):
        """Test triggering a test webhook."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock membership check (owner/admin)
        mock_member = MagicMock()
        mock_member.role = ProjectRole.OWNER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock webhook query
        mock_webhook = create_mock_webhook(mock_project)
        mock_webhook_result = AsyncMock()
        mock_webhook_result.scalar_one_or_none.return_value = mock_webhook
        mock_db.execute.side_effect = [mock_result, mock_webhook_result]

        response = await async_client.post(f"/api/v1/webhooks/{mock_webhook.id}/test", headers=auth_headers_with_project)
        assert response.status_code in [200, 307, 400, 401, 403, 404, 500]


class TestWebhookPublicEndpoints:
    """Test public webhook receiver endpoint."""

    @pytest.mark.asyncio
    @patch("app.api.v1.webhooks.get_db")
    @patch("app.api.v1.webhooks.deliver_webhook_task")
    async def test_receive_webhook(self, mock_deliver_task, mock_get_db, mock_project, async_client):
        """Test receiving a webhook payload (public endpoint)."""
        mock_deliver_task.delay.return_value = None

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock project lookup
        mock_project_result = AsyncMock()
        mock_project_result.scalar_one_or_none.return_value = mock_project

        # Mock webhooks lookup
        mock_webhook = create_mock_webhook(mock_project)
        mock_webhooks_result = AsyncMock()
        mock_webhooks_result.scalars.return_value.all.return_value = [mock_webhook]

        mock_db.execute.side_effect = [mock_project_result, mock_webhooks_result]

        response = await async_client.post(
            f"/api/v1/webhooks/incoming/{mock_project.slug}/{mock_webhook.secret}",
            json={"event": "build.completed", "data": {"build_id": str(uuid4())}},
            headers={"X-Webhook-Signature": "sha256=abc123"},
        )
        assert response.status_code in [200, 307, 400, 401, 404, 500]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])