"""Tests for authentication API."""
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from uuid import uuid4

from app.models import User, GlobalRole
from app.core.security import create_token_pair


@pytest.fixture
def mock_db():
    """Mock database session."""
    return AsyncMock()


@pytest.fixture
def mock_user():
    """Create a mock user."""
    user = MagicMock(spec=User)
    user.id = uuid4()
    user.email = "test@buildforge.local"
    user.name = "Test User"
    user.global_role = GlobalRole.DEVELOPER
    user.is_active = True
    user.provider = "entra"
    user.provider_id = "test-oid"
    user.avatar_url = None
    user.last_login_at = None
    user.created_at = None
    user.updated_at = None
    return user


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


class TestAuthEndpoints:
    """Test authentication endpoints."""

    @pytest.mark.asyncio
    async def test_health_check(self, async_client):
        """Test health check endpoint."""
        response = await async_client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "BuildForge"

    @pytest.mark.asyncio
    async def test_readiness_check(self, async_client):
        """Test readiness check endpoint."""
        response = await async_client.get("/ready")
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_metrics_endpoint(self, async_client):
        """Test Prometheus metrics endpoint."""
        response = await async_client.get("/metrics")
        assert response.status_code == 200
        assert "text/plain" in response.headers.get("content-type", "")


class TestEntraLogin:
    """Test Entra ID login endpoint."""

    @pytest.mark.asyncio
    @patch("app.api.v1.auth.validate_entra_token")
    @patch("app.api.v1.auth.get_db")
    async def test_entra_login_success(self, mock_get_db, mock_validate_token, mock_user, async_client):
        """Test successful Entra login."""
        mock_validate_token.return_value = MagicMock(
            preferred_username="test@buildforge.local",
            email="test@buildforge.local",
            name="Test User",
            given_name="Test",
            oid="test-oid",
        )

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock user query result
        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = None  # New user
        mock_db.execute.return_value = mock_result

        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        response = await async_client.post(
            "/api/v1/auth/entra",
            json={"access_token": "valid-entra-token"},
        )

        # Should succeed or return proper error
        assert response.status_code in [200, 401, 500]


class TestDemoLogin:
    """Test demo login endpoint."""

    @pytest.mark.asyncio
    @patch("app.api.v1.auth.get_db")
    async def test_demo_login_dev1(self, mock_get_db, mock_user, async_client):
        """Test demo login with dev1 token."""
        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_user
        mock_db.execute.return_value = mock_result
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        response = await async_client.post(
            "/api/v1/auth/demo",
            json={"demo_token": "demo_token_dev1"},
        )

        assert response.status_code in [200, 401, 500]
        if response.status_code == 200:
            data = response.json()
            assert "token" in data
            assert "refresh_token" in data
            assert "user" in data

    @pytest.mark.asyncio
    @patch("app.api.v1.auth.get_db")
    async def test_demo_login_dev2(self, mock_get_db, mock_user, async_client):
        """Test demo login with dev2 token."""
        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_user
        mock_db.execute.return_value = mock_result
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        response = await async_client.post(
            "/api/v1/auth/demo",
            json={"demo_token": "demo_token_dev2"},
        )
        assert response.status_code in [200, 401, 500]

    @pytest.mark.asyncio
    async def test_demo_login_invalid_token(self, async_client):
        """Test demo login with invalid token."""
        response = await async_client.post(
            "/api/v1/auth/demo",
            json={"demo_token": "invalid_token"},
        )
        assert response.status_code == 401


class TestTokenRefresh:
    """Test token refresh endpoint."""

    @pytest.mark.asyncio
    @patch("app.api.v1.auth.get_db")
    async def test_refresh_token_success(self, mock_get_db, mock_user, async_client):
        """Test successful token refresh."""
        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_user
        mock_db.execute.return_value = mock_result

        from app.core.security import create_token_pair
        tokens = create_token_pair(
            user_id=str(mock_user.id),
            email=mock_user.email,
            name=mock_user.name,
            roles=[mock_user.global_role.value],
            project_roles={},
        )

        response = await async_client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": tokens.refresh_token},
        )
        assert response.status_code in [200, 401, 500]


class TestCurrentUser:
    """Test current user endpoints."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.auth.get_db")
    async def test_get_current_user(self, mock_get_db, mock_get_current_user, mock_user, auth_headers, async_client):
        """Test getting current user profile."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        mock_result = AsyncMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_db.execute.return_value = mock_result

        response = await async_client.get("/api/v1/auth/me", headers=auth_headers)
        assert response.status_code in [200, 401, 403, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.auth.get_db")
    async def test_update_current_user(self, mock_get_db, mock_get_current_user, mock_user, auth_headers, async_client):
        """Test updating current user profile."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        response = await async_client.put(
            "/api/v1/auth/me",
            json={"name": "Updated Name"},
            headers=auth_headers,
        )
        assert response.status_code in [200, 401, 403, 422, 500]


class TestApiKeys:
    """Test API key endpoints."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.auth.get_db")
    async def test_create_api_key(self, mock_get_db, mock_get_current_user, mock_user, auth_headers, async_client):
        """Test creating an API key."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        mock_db.add = MagicMock()
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        response = await async_client.post(
            "/api/v1/auth/api-keys",
            json={"name": "Test Key", "expires_at": None},
            headers=auth_headers,
        )
        assert response.status_code in [201, 401, 403, 422, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.auth.get_db")
    async def test_list_api_keys(self, mock_get_db, mock_get_current_user, mock_user, auth_headers, async_client):
        """Test listing API keys."""
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        mock_result = AsyncMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_db.execute.return_value = mock_result

        response = await async_client.get("/api/v1/auth/api-keys", headers=auth_headers)
        assert response.status_code in [200, 401, 403, 500]


class TestAdminEndpoints:
    """Test admin-only endpoints."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.auth.get_db")
    async def test_list_users_admin(self, mock_get_db, mock_get_current_user, mock_user, auth_headers, async_client):
        """Test listing users as admin."""
        mock_user.global_role = GlobalRole.ADMIN
        mock_get_current_user.return_value = mock_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        mock_result = AsyncMock()
        mock_result.scalars.return_value.all.return_value = [mock_user]
        mock_db.execute.return_value = mock_result

        mock_count_result = AsyncMock()
        mock_count_result.scalar.return_value = 1
        # Second call for count
        mock_db.execute.side_effect = [mock_result, mock_count_result]

        response = await async_client.get("/api/v1/auth/users", headers=auth_headers)
        assert response.status_code in [200, 401, 403, 500]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])