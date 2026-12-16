"""Secrets and credential management models (OpenBao references)."""
import enum
from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class SecretType(str, enum.Enum):
    """Types of secrets stored as OpenBao references."""
    ANDROID_KEYSTORE = "android_keystore"
    ANDROID_KEY_PASSWORD = "android_key_password"
    ANDROID_KEYSTORE_PASSWORD = "android_keystore_password"
    IOS_CERTIFICATE = "ios_certificate"
    IOS_CERTIFICATE_PASSWORD = "ios_certificate_password"
    IOS_PROVISIONING_PROFILE = "ios_provisioning_profile"
    GITHUB_TOKEN = "github_token"
    GITLAB_TOKEN = "gitlab_token"
    AZURE_DEVOPS_TOKEN = "azure_devops_token"
    EXPO_TOKEN = "expo_token"
    S3_ACCESS_KEY = "s3_access_key"
    S3_SECRET_KEY = "s3_secret_key"
    SLACK_WEBHOOK = "slack_webhook"
    TEAMS_WEBHOOK = "teams_webhook"
    SMTP_PASSWORD = "smtp_password"
    GENERIC = "generic"


class SecretReference(Base):
    """Reference to a secret stored in OpenBao/Vault."""
    __tablename__ = "secret_references"
    __table_args__ = (
        Index("ix_secret_references_project_id", "project_id"),
        Index("ix_secret_references_type", "secret_type"),
        Index("ix_secret_references_path", "vault_path"),
    )

    id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    project_id: Mapped[Optional[uuid4]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=True,
        comment="Null for global secrets",
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    secret_type: Mapped[SecretType] = mapped_column(
        Enum(SecretType, native_enum=False),
        default=SecretType.GENERIC,
        nullable=False,
    )
    vault_path: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        comment="Full path in OpenBao/Vault (e.g., secret/data/projects/proj-1/android/keystore)",
    )
    vault_key: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="Key within the secret (e.g., keystore_base64, password)",
    )
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_by_id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    last_synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    project: Mapped[Optional["Project"]] = relationship("Project")
    created_by: Mapped["User"] = relationship("User")

    def __repr__(self) -> str:
        return f"<SecretReference(name={self.name}, type={self.secret_type}, path={self.vault_path})>"


class SigningCredential(Base):
    """Signing credentials for app builds (references to secrets)."""
    __tablename__ = "signing_credentials"
    __table_args__ = (
        Index("ix_signing_credentials_project_id", "project_id"),
        Index("ix_signing_credentials_type", "credential_type"),
    )

    id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    project_id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    credential_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        comment="android_keystore, ios_certificate, ios_provisioning_profile",
    )
    # References to secret_references
    primary_secret_ref_id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("secret_references.id", ondelete="RESTRICT"),
        nullable=False,
    )
    password_secret_ref_id: Mapped[Optional[uuid4]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("secret_references.id", ondelete="SET NULL"),
        nullable=True,
    )
    # Metadata
    alias: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    key_algorithm: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    key_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_default: Mapped[bool] = mapped_column(default=False, nullable=False)
    created_by_id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relationships
    project: Mapped["Project"] = relationship("Project")
    primary_secret: Mapped["SecretReference"] = relationship(
        "SecretReference",
        foreign_keys=[primary_secret_ref_id],
    )
    password_secret: Mapped[Optional["SecretReference"]] = relationship(
        "SecretReference",
        foreign_keys=[password_secret_ref_id],
    )
    created_by: Mapped["User"] = relationship("User")

    def __repr__(self) -> str:
        return f"<SigningCredential(name={self.name}, type={self.credential_type})>"