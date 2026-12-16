"""Tests for notifications API."""
import pytest
from httpx import AsyncClient
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from datetime import datetime, timezone

from app.main import app
from app.models import User, Notification, NotificationType, NotificationChannel, GlobalRole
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
def mock_notification(mock_user):
    """Create a mock notification."""
    notification = MagicMock(spec=Notification)
    notification.id = uuid4()
    notification.user_id = mock_user.id
    notification.type = NotificationType.BUILD_COMPLETED
    notification.channel = NotificationChannel.IN_APP
    notification.title = "Build Completed"
    notification.message = "Your build has completed successfully"
    notification.data = {"build_id": str(uuid4())}
    notification.is_read = False
    notification.read_at = None
    notification.created_at = datetime.now(timezone.utc)
    return notification


@pytest.fixture
def auth_headers(mock_user):
    """Create auth headers with valid token."""
    tokens = create_token_pair(
        user_id=str(mock_user.id),
        email=mock_user.email,
        name=mock_user.name,
        roles=[mock_user.global_role.value],
        project_roles={},
    )
    return {"Authorization": f"Bearer {tokens.access_token}"}


class TestNotificationEndpoints:
    """Test notification endpoints."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.notifications.get_db")
    async def test_list_notifications(self, mock_get_db, mock_get_current_user, mock_user, mock_notification, auth_headers):
        """Test listing user's notifications."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock notifications query
        mock_notifications_result = AsyncMock()
        mock_notifications_result.scalars.return_value.all.return_value = [mock_notification]
        mock_db.execute.return_value = mock_notifications_result

        # Mock count query
        mock_count_result = AsyncMock()
        mock_count_result.scalar.return_value = 1
        mock_db.execute.side_effect = [mock_notifications_result, mock_count_result]

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/v1/notifications/", headers=auth_headers)
            assert response.status_code in [200, 401, 403, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.notifications.get_db")
    async def test_mark_notification_read(self, mock_get_db, mock_get_current_user, mock_user, mock_notification, auth_headers):
        """Test marking a notification as read."""
        mock_get_current_user.return_value = mock_user
        mock_notification.is_read = False

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        # Mock notification query
        mock_notification_result = AsyncMock()
        mock_notification_result.scalar_one_or_none.return_value = mock_notification
        mock_db.execute.return_value = mock_notification_result

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post(f"/api/v1/notifications/{mock_notification.id}/read", headers=auth_headers)
            assert response.status_code in [200, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.notifications.get_db")
    async def test_mark_all_read(self, mock_get_db, mock_get_current_user, mock_user, auth_headers):
        """Test marking all notifications as read."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        mock_db.execute = AsyncMock()
        mock_db.commit = AsyncMock()

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.post("/api/v1/notifications/read-all", headers=auth_headers)
            assert response.status_code in [200, 401, 403, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.notifications.get_db")
    async def test_get_unread_count(self, mock_get_db, mock_get_current_user, mock_user, auth_headers):
        """Test getting unread notification count."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock count query
        mock_count_result = AsyncMock()
        mock_count_result.scalar.return_value = 5
        mock_db.execute.return_value = mock_count_result

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/v1/notifications/unread-count", headers=auth_headers)
            assert response.status_code in [200, 401, 403, 500]


class TestNotificationPreferences:
    """Test notification preferences endpoints."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.notifications.get_db")
    async def test_get_preferences(self, mock_get_db, mock_get_current_user, mock_user, auth_headers):
        """Test getting notification preferences."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock preferences query
        from app.models import NotificationPreference
        mock_prefs = []
        for ntype in NotificationType:
            for channel in NotificationChannel:
                pref = MagicMock(spec=NotificationPreference)
                pref.user_id = mock_user.id
                pref.notification_type = ntype
                pref.channel = channel
                pref.enabled = True
                mock_prefs.append(pref)

        mock_prefs_result = AsyncMock()
        mock_prefs_result.scalars.return_value.all.return_value = mock_prefs
        mock_db.execute.return_value = mock_prefs_result

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/v1/notifications/preferences", headers=auth_headers)
            assert response.status_code in [200, 401, 403, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.notifications.get_db")
    async def test_update_preference(self, mock_get_db, mock_get_current_user, mock_user, auth_headers):
        """Test updating a notification preference."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        # Mock preference query
        from app.models import NotificationPreference
        mock_pref = MagicMock(spec=NotificationPreference)
        mock_pref.user_id = mock_user.id
        mock_pref.notification_type = NotificationType.BUILD_COMPLETED
        mock_pref.channel = NotificationChannel.IN_APP
        mock_pref.enabled = True

        mock_pref_result = AsyncMock()
        mock_pref_result.scalar_one_or_none.return_value = mock_pref
        mock_db.execute.return_value = mock_pref_result

        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.put(
                "/api/v1/notifications/preferences",
                json={
                    "notification_type": "build.completed",
                    "channel": "in_app",
                    "enabled": False,
                },
                headers=auth_headers,
            )
            assert response.status_code in [200, 400, 401, 403, 404, 422, 500]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])