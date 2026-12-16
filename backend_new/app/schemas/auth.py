"""Authentication schemas."""
from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


# Entra ID / OAuth
class EntraTokenRequest(BaseModel):
    access_token: str = Field(..., description="Entra ID access token")


class EntraTokenResponse(BaseModel):
    token: str
    refresh_token: str
    user: "UserResponse"
    project_roles: Dict[str, str] = {}
    is_new: bool = False


# Demo login
class DemoLoginRequest(BaseModel):
    demo_token: str = Field(..., description="Demo token: demo_token_dev1, demo_token_dev2, demo_token_viewer")


# Token refresh
class TokenRefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


# User
class UserBase(BaseModel):
    email: EmailStr
    name: Optional[str] = None
    avatar_url: Optional[str] = None


class UserCreate(UserBase):
    provider: str = "entra"
    provider_id: str
    global_role: str = "DEVELOPER"


class UserUpdate(BaseModel):
    name: Optional[str] = None
    avatar_url: Optional[str] = None


class UserResponse(UserBase):
    id: UUID
    provider: str
    global_role: str
    is_active: bool
    last_login_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    project_roles: Dict[str, str] = {}

    class Config:
        from_attributes = True


class UserWithStats(UserResponse):
    project_count: int = 0
    build_count: int = 0


# Current user
class CurrentUserResponse(UserResponse):
    pass


# Admin user management
class UserListResponse(BaseModel):
    users: List[UserWithStats]
    total: int
    limit: int
    offset: int


class UserRoleUpdate(BaseModel):
    role: str = Field(..., pattern="^(ADMIN|DEVELOPER|VIEWER)$")


# API Keys
class ApiKeyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    expires_at: Optional[datetime] = None


class ApiKeyResponse(BaseModel):
    id: UUID
    name: str
    prefix: str
    key: Optional[str] = None  # Only returned on creation
    last_used_at: Optional[datetime]
    expires_at: Optional[datetime]
    created_at: datetime

    class Config:
        from_attributes = True


class ApiKeyListResponse(BaseModel):
    keys: List[ApiKeyResponse]


# Audit log
class AuditLogResponse(BaseModel):
    id: UUID
    user_id: Optional[UUID]
    action: str
    entity: str
    entity_id: Optional[str]
    meta: Optional[dict]
    ip_address: Optional[str]
    user_agent: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


# Rebuild models to resolve forward references
EntraTokenResponse.model_rebuild()
UserUpdate.model_rebuild()
UserWithStats.model_rebuild()
UserListResponse.model_rebuild()
ApiKeyResponse.model_rebuild()
ApiKeyListResponse.model_rebuild()
AuditLogResponse.model_rebuild()