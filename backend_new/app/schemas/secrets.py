"""Secrets and credential management schemas."""
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class SecretReferenceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    secret_type: str = Field(..., pattern="^(android_keystore|android_key_password|android_keystore_password|ios_certificate|ios_certificate_password|ios_provisioning_profile|github_token|gitlab_token|azure_devops_token|expo_token|s3_access_key|s3_secret_key|slack_webhook|teams_webhook|smtp_password|generic)$")
    vault_path: str = Field(..., min_length=1, max_length=500)
    vault_key: str = Field(..., min_length=1, max_length=100)


class SecretReferenceUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    vault_path: Optional[str] = Field(None, min_length=1, max_length=500)
    vault_key: Optional[str] = Field(None, min_length=1, max_length=100)
    is_active: Optional[bool] = None


class SecretReferenceResponse(BaseModel):
    id: UUID
    project_id: Optional[UUID]
    name: str
    description: Optional[str]
    secret_type: str
    vault_path: str
    vault_key: str
    is_active: bool
    created_by_id: UUID
    created_at: datetime
    updated_at: datetime
    last_synced_at: Optional[datetime]
    project_name: Optional[str] = None

    class Config:
        from_attributes = True


class SecretReferenceTest(BaseModel):
    """Test if a secret reference can be resolved."""
    vault_path: str
    vault_key: str


class SecretReferenceTestResponse(BaseModel):
    success: bool
    value_preview: Optional[str] = None  # First/last few chars only
    error: Optional[str] = None


class SigningCredentialCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    credential_type: str = Field(..., pattern="^(android_keystore|ios_certificate|ios_provisioning_profile)$")
    primary_secret_ref_id: UUID
    password_secret_ref_id: Optional[UUID] = None
    alias: Optional[str] = None
    key_algorithm: Optional[str] = None
    key_size: Optional[int] = None
    expires_at: Optional[datetime] = None
    is_default: bool = False


class SigningCredentialUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    alias: Optional[str] = None
    key_algorithm: Optional[str] = None
    key_size: Optional[int] = None
    expires_at: Optional[datetime] = None
    is_default: Optional[bool] = None


class SigningCredentialResponse(BaseModel):
    id: UUID
    project_id: UUID
    name: str
    credential_type: str
    primary_secret_ref_id: UUID
    password_secret_ref_id: Optional[UUID]
    alias: Optional[str]
    key_algorithm: Optional[str]
    key_size: Optional[int]
    expires_at: Optional[datetime]
    is_default: bool
    created_by_id: UUID
    created_at: datetime
    updated_at: datetime
    # Relations
    primary_secret_name: Optional[str] = None
    password_secret_name: Optional[str] = None
    is_expired: bool = False

    class Config:
        from_attributes = True


class SecretSyncRequest(BaseModel):
    """Request to sync a secret from OpenBao."""
    secret_ref_id: UUID


class SecretSyncResponse(BaseModel):
    success: bool
    last_synced_at: Optional[datetime] = None
    error: Optional[str] = None