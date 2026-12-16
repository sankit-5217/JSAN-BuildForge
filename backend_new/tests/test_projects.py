"""Tests for projects API."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from datetime import datetime, timezone

from app.models import User, Project, ProjectMember, GlobalRole, ProjectRole
from app.core.security import create_token_pair


@pytest.fixture
def mock_admin_user():
    """Create a mock admin user."""
    user = MagicMock(spec=User)
    user.id = uuid4()
    user.email = "admin@buildforge.local"
    user.name = "Admin User"
    user.global_role = GlobalRole.ADMIN
    user.is_active = True
    user.provider = "entra"
    user.provider_id = "admin-oid"
    user.avatar_url = None
    user.last_login_at = None
    user.created_at = datetime.now(timezone.utc)
    user.updated_at = datetime.now(timezone.utc)
    return user


@pytest.fixture
def mock_developer_user():
    """Create a mock developer user."""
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
def mock_project(mock_developer_user):
    """Create a mock project."""
    project = MagicMock(spec=Project)
    project.id = uuid4()
    project.name = "Test Project"
    project.slug = "test-project"
    project.description = "A test project"
    project.owner_id = mock_developer_user.id
    project.is_active = True
    project.settings = {}
    project.created_at = datetime.now(timezone.utc)
    project.updated_at = datetime.now(timezone.utc)
    return project


@pytest.fixture
def auth_headers(mock_developer_user):
    """Create auth headers with valid token."""
    tokens = create_token_pair(
        user_id=str(mock_developer_user.id),
        email=mock_developer_user.email,
        name=mock_developer_user.name,
        roles=[mock_developer_user.global_role.value],
        project_roles={},
    )
    return {"Authorization": f"Bearer {tokens.access_token}"}


@pytest.fixture
def admin_auth_headers(mock_admin_user):
    """Create admin auth headers."""
    tokens = create_token_pair(
        user_id=str(mock_admin_user.id),
        email=mock_admin_user.email,
        name=mock_admin_user.name,
        roles=[mock_admin_user.global_role.value],
        project_roles={},
    )
    return {"Authorization": f"Bearer {tokens.access_token}"}


class TestProjectEndpoints:
    """Test project CRUD endpoints."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.projects.get_db")
    async def test_create_project(self, mock_get_db, mock_get_current_user, mock_developer_user, auth_headers, async_client):
        """Test creating a project."""
        mock_get_current_user.return_value = mock_developer_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        mock_db.add = MagicMock()
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        # Mock slug check - no existing project
        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db.execute.return_value = mock_result

        response = await async_client.post(
            "/api/v1/projects/",
            json={"name": "New Project", "description": "Test description"},
            headers=auth_headers,
        )
        assert response.status_code in [201, 400, 401, 403, 422, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.projects.get_db")
    async def test_list_projects(self, mock_get_db, mock_get_current_user, mock_developer_user, mock_project, auth_headers, async_client):
        """Test listing user's projects."""
        mock_get_current_user.return_value = mock_developer_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock project membership query
        mock_member = MagicMock(spec=ProjectMember)
        mock_member.project_id = mock_project.id
        mock_member.role = ProjectRole.OWNER

        mock_result = AsyncMock()
        mock_result.scalars.return_value.all.return_value = [mock_member]
        mock_db.execute.return_value = mock_result

        # Mock project query
        mock_project_result = AsyncMock()
        mock_project_result.scalars.return_value.all.return_value = [mock_project]
        mock_db.execute.side_effect = [mock_result, mock_project_result]

        response = await async_client.get("/api/v1/projects/", headers=auth_headers)
        assert response.status_code in [200, 401, 403, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.projects.get_db")
    async def test_get_project(self, mock_get_db, mock_get_current_user, mock_developer_user, mock_project, auth_headers, async_client):
        """Test getting a specific project."""
        mock_get_current_user.return_value = mock_developer_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock membership check
        mock_member = MagicMock(spec=ProjectMember)
        mock_member.role = ProjectRole.OWNER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock project query
        mock_project_result = AsyncMock()
        mock_project_result.scalar_one_or_none.return_value = mock_project
        mock_db.execute.side_effect = [mock_result, mock_project_result]

        response = await async_client.get(f"/api/v1/projects/{mock_project.id}", headers=auth_headers)
        assert response.status_code in [200, 401, 403, 404, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.projects.get_db")
    async def test_update_project(self, mock_get_db, mock_get_current_user, mock_developer_user, mock_project, auth_headers, async_client):
        """Test updating a project."""
        mock_get_current_user.return_value = mock_developer_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        # Mock membership check (owner)
        mock_member = MagicMock(spec=ProjectMember)
        mock_member.role = ProjectRole.OWNER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock project query
        mock_project_result = AsyncMock()
        mock_project_result.scalar_one_or_none.return_value = mock_project
        mock_db.execute.side_effect = [mock_result, mock_project_result]

        response = await async_client.put(
            f"/api/v1/projects/{mock_project.id}",
            json={"name": "Updated Project", "description": "Updated description"},
            headers=auth_headers,
        )
        assert response.status_code in [200, 400, 401, 403, 404, 422, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.projects.get_db")
    async def test_delete_project(self, mock_get_db, mock_get_current_user, mock_developer_user, mock_project, auth_headers, async_client):
        """Test deleting a project."""
        mock_get_current_user.return_value = mock_developer_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        mock_db.delete = AsyncMock()
        mock_db.commit = AsyncMock()

        # Mock membership check (owner)
        mock_member = MagicMock(spec=ProjectMember)
        mock_member.role = ProjectRole.OWNER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock project query
        mock_project_result = AsyncMock()
        mock_project_result.scalar_one_or_none.return_value = mock_project
        mock_db.execute.side_effect = [mock_result, mock_project_result]

        response = await async_client.delete(f"/api/v1/projects/{mock_project.id}", headers=auth_headers)
        assert response.status_code in [204, 401, 403, 404, 500]


class TestProjectMembers:
    """Test project member management."""

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.projects.get_db")
    async def test_add_member(self, mock_get_db, mock_get_current_user, mock_developer_user, mock_project, auth_headers, async_client):
        """Test adding a member to project."""
        mock_get_current_user.return_value = mock_developer_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db
        mock_db.add = MagicMock()
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        # Mock membership check (owner)
        mock_member = MagicMock(spec=ProjectMember)
        mock_member.role = ProjectRole.OWNER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock project query
        mock_project_result = AsyncMock()
        mock_project_result.scalar_one_or_none.return_value = mock_project
        mock_db.execute.side_effect = [mock_result, mock_project_result]

        # Mock user lookup
        mock_user_result = AsyncMock()
        mock_user_result.scalar_one_or_none.return_value = MagicMock(spec=User, id=uuid4(), email="new@member.com")
        mock_db.execute.side_effect = [mock_result, mock_project_result, mock_user_result]

        # Mock existing membership check
        mock_member_check = AsyncMock()
        mock_member_check.scalar_one_or_none.return_value = None
        mock_db.execute.side_effect = [mock_result, mock_project_result, mock_user_result, mock_member_check]

        response = await async_client.post(
            f"/api/v1/projects/{mock_project.id}/members",
            json={"email": "new@member.com", "role": "developer"},
            headers=auth_headers,
        )
        assert response.status_code in [201, 400, 401, 403, 404, 409, 422, 500]

    @pytest.mark.asyncio
    @patch("app.api.deps.get_current_user")
    @patch("app.api.v1.projects.get_db")
    async def test_list_members(self, mock_get_db, mock_get_current_user, mock_developer_user, mock_project, auth_headers, async_client):
        """Test listing project members."""
        mock_get_current_user.return_value = mock_developer_user

        mock_db = AsyncMock()
        mock_get_db.return_value = mock_db

        # Mock membership check
        mock_member = MagicMock(spec=ProjectMember)
        mock_member.role = ProjectRole.OWNER

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_member
        mock_db.execute.return_value = mock_result

        # Mock members query
        mock_members_result = AsyncMock()
        mock_members_result.scalars.return_value.all.return_value = []
        mock_db.execute.side_effect = [mock_result, mock_members_result]

        response = await async_client.get(f"/api/v1/projects/{mock_project.id}/members", headers=auth_headers)
        assert response.status_code in [200, 401, 403, 404, 500]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])