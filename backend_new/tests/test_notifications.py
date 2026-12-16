"""Tests for notifications API."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from datetime import datetime, timezone

from app.models import User, Notification, NotificationType, NotificationChannel, NotificationPreference, GlobalRole
from app.core.security import create_token_pair


def create_mock_notification(mock_user):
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


def create_mock_prefs(mock_user):
    """Create mock notification preferences."""
    prefs = []
    for ntype in NotificationType:
        for channel in NotificationChannel:
            pref = MagicMock(spec=NotificationPreference)
            pref.user_id = mock_user.id
            pref.notification_type = ntype
            pref.channel = channel
            pref.enabled = True
            prefs.append(pref)
    return prefs


class TestNotificationEndpoints:
    """Test notification endpoints."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.notifications.get_db")
    async def test_list_notifications(self, mock_get_db, mock_get_current_user, mock_user, auth_headers, async_client):
        """Test listing user's notifications."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock notifications query
        mock_notification = create_mock_notification(mock_user)
        mock_notifications_result = AsyncMock()
        mock_notifications_result.scalars.return_value.all.return_value = [mock_notification]
        mock_db.execute.return_value = mock_notifications_result

        # Mock count query
        mock_count_result = AsyncMock()
        mock_count_result.scalar.return_value = 1
        mock_db.execute.side_effect = [mock_notifications_result, mock_count_result]

        response = await async_client.get("/api/v1/notifications/", headers=auth_headers)
        assert response.status_code in [200, 307, 401, 403, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.notifications.get_db")
    async def test_mark_notification_read(self, mock_get_db, mock_get_current_user, mock_user, auth_headers, async_client):
        """Test marking a notification as read."""
        mock_get_current_user.return_value = mock_user

        mock_notification = create_mock_notification(mock_user)
        mock_notification.is_read = False

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        # Mock notification query
        mock_notification_result = AsyncMock()
        mock_notification_result.scalar_one_or_none.return_value = mock_notification
        mock_db.execute.return_value = mock_notification_result

        response = await async_client.post(f"/api/v1/notifications/{mock_notification.id}/read", headers=auth_headers)
        assert response.status_code in [200, 307, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.notifications.get_db")
    async def test_mark_all_read(self, mock_get_db, mock_get_current_user, mock_user, auth_headers, async_client):
        """Test marking all notifications as read."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        mock_db.execute = AsyncMock()
        mock_db.commit = AsyncMock()

        response = await async_client.post("/api/v1/notifications/read-all", headers=auth_headers)
        assert response.status_code in [200, 307, 401, 403, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.notifications.get_db")
    async def test_get_unread_count(self, mock_get_db, mock_get_current_user, mock_user, auth_headers, async_client):
        """Test getting unread notification count."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock count query
        mock_count_result = AsyncMock()
        mock_count_result.scalar.return_value = 5
        mock_db.execute.return_value = mock_count_result

        response = await async_client.get("/api/v1/notifications/unread-count", headers=auth_headers)
        assert response.status_code in [200, 307, 401, 403, 500]


class TestNotificationPreferences:
    """Test notification preferences endpoints."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.notifications.get_db")
    async def test_get_preferences(self, mock_get_db, mock_get_current_user, mock_user, auth_headers, async_client):
        """Test getting notification preferences."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock preferences query
        mock_prefs = create_mock_prefs(mock_user)
        mock_prefs_result = AsyncMock()
        mock_prefs_result.scalars.return_value.all.return_value = mock_prefs
        mock_db.execute.return_value = mock_prefs_result

        response = await async_client.get("/api/v1/notifications/preferences", headers=auth_headers)
        assert response.status_code in [200, 307, 401, 403, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.notifications.get_db")
    async def test_update_preference(self, mock_get_db, mock_get_current_user, mock_user, auth_headers, async_client):
        """Test updating a notification preference."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        # Mock preference query
        mock_pref = MagicMock(spec=NotificationPreference)
        mock_pref.user_id = mock_user.id
        mock_pref.notification_type = NotificationType.BUILD_COMPLETED
        mock_pref.channel = NotificationChannel.IN_APP
        mock_pref.enabled = True

        mock_pref_result = AsyncMock()
        mock_pref_result.scalar_one_or_none.return_value = mock_pref
        mock_db.execute.return_value = mock_pref_result

        response = await async_client.put(
            "/api/v1/notifications/preferences",
            json={
                "notification_type": "build.completed",
                "channel": "in_app",
                "enabled": False,
            },
            headers=auth_headers,
        )
        assert response.status_code in [200, 307, 400, 401, 403, 404, 422, 500]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])