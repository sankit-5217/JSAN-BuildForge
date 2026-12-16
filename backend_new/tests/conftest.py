"""Shared test configuration and fixtures."""
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4
from datetime import datetime, timezone

from app.main import app
from app.models import User, GlobalRole, ProjectRole
from app.core.security import create_token_pair


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests."""
    import asyncio
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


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
    user.created_at = datetime.now(timezone.utc)
    user.updated_at = datetime.now(timezone.utc)
    return user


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
def auth_headers(mock_user):
    """Create auth headers with valid token for developer."""
    tokens = create_token_pair(
        user_id=str(mock_user.id),
        email=mock_user.email,
        name=mock_user.name,
        roles=[mock_user.global_role.value],
        project_roles={},
    )
    return {"Authorization": f"Bearer {tokens.access_token}"}


@pytest.fixture
def auth_headers_with_project(mock_user, mock_project):
    """Create auth headers with valid token including project role."""
    tokens = create_token_pair(
        user_id=str(mock_user.id),
        email=mock_user.email,
        name=mock_user.name,
        roles=[mock_user.global_role.value],
        project_roles={str(mock_project.id): ProjectRole.DEVELOPER.value},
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


@pytest.fixture
def mock_project(mock_user):
    """Create a mock project."""
    from app.models import Project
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
def mock_member(mock_user, mock_project):
    """Create a mock project member."""
    from app.models import ProjectMember
    member = MagicMock(spec=ProjectMember)
    member.id = uuid4()
    member.project_id = mock_project.id
    member.user_id = mock_user.id
    member.role = ProjectRole.DEVELOPER
    member.created_at = datetime.now(timezone.utc)
    return member


@pytest.fixture
def mock_owner_member(mock_user, mock_project):
    """Create a mock project owner member."""
    from app.models import ProjectMember
    member = MagicMock(spec=ProjectMember)
    member.id = uuid4()
    member.project_id = mock_project.id
    member.user_id = mock_user.id
    member.role = ProjectRole.OWNER
    member.created_at = datetime.now(timezone.utc)
    return member


@pytest_asyncio.fixture
async def async_client():
    """Create async test client."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.fixture
def mock_db():
    """Create a mock database session."""
    return AsyncMock()


# Mock helpers
class MockResult:
    """Mock SQLAlchemy result."""

    def __init__(self, scalar_result=None, scalars_result=None):
        self._scalar_result = scalar_result
        self._scalars_result = scalars_result

    def scalar_one_or_none(self):
        return self._scalar_result

    def scalar(self):
        return self._scalar_result

    def scalars(self):
        mock_scalars = MagicMock()
        mock_scalars.all.return_value = self._scalars_result or []
        return mock_scalars

    def all(self):
        return self._scalars_result or []


def create_mock_result(scalar=None, scalars=None):
    """Create a mock result with specified return values."""
    return MockResult(scalar_result=scalar, scalars_result=scalars)


# Pytest configuration
def pytest_configure(config):
    """Configure pytest."""
    config.addinivalue_line(
        "markers", "asyncio: mark test as async"
    )
    config.addinivalue_line(
        "markers", "integration: mark test as integration test"
    )
    config.addinivalue_line(
        "markers", "unit: mark test as unit test"
    )