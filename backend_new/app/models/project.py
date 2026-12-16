"""Project and repository models."""
import enum
from datetime import datetime
from typing import List, Optional
from uuid import uuid4

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class RepositoryProvider(str, enum.Enum):
    """Supported Git repository providers."""
    GITHUB = "github"
    GITLAB = "gitlab"
    AZURE_DEVOPS = "azure_devops"
    BITBUCKET = "bitbucket"
    GENERIC = "generic"


class RepositoryAuthType(str, enum.Enum):
    """Repository authentication types."""
    HTTPS_TOKEN = "https_token"
    SSH_KEY = "ssh_key"
    OAUTH = "oauth"
    NONE = "none"


class Project(Base):
    """Project model."""
    __tablename__ = "projects"
    __table_args__ = (
        Index("ix_projects_is_active", "is_active"),
    )

    id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)

    # Repository configuration
    repository_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    repository_provider: Mapped[Optional[RepositoryProvider]] = mapped_column(
        Enum(RepositoryProvider, native_enum=False),
        nullable=True,
    )
    repository_branch: Mapped[str] = mapped_column(String(255), default="main", nullable=False)
    repository_auth_type: Mapped[Optional[RepositoryAuthType]] = mapped_column(
        Enum(RepositoryAuthType, native_enum=False),
        nullable=True,
    )
    repository_credentials_ref: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="Reference to OpenBao/Vault secret path",
    )

    # Build configuration
    build_command: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    build_env_vars: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="JSON string of environment variables",
    )
    framework: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="Detected framework: gradle, xcode, flutter, react-native, expo",
    )
    android_keystore_ref: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="Reference to OpenBao/Vault secret path for Android keystore",
    )
    ios_cert_ref: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="Reference to OpenBao/Vault secret path for iOS certificates",
    )

    # Notifications
    notify_on_build_failure: Mapped[bool] = mapped_column(default=True, nullable=False)
    notify_on_build_success: Mapped[bool] = mapped_column(default=False, nullable=False)
    slack_webhook_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    teams_webhook_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Retention
    artifact_retention_days: Mapped[int] = mapped_column(default=90, nullable=False)
    max_artifacts_per_build: Mapped[int] = mapped_column(default=10, nullable=False)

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
    members: Mapped[List["ProjectMember"]] = relationship(
        "ProjectMember",
        back_populates="project",
        cascade="all, delete-orphan",
    )
    builds: Mapped[List["Build"]] = relationship(
        "Build",
        back_populates="project",
        cascade="all, delete-orphan",
    )
    artifacts: Mapped[List["Artifact"]] = relationship(
        "Artifact",
        back_populates="project",
        cascade="all, delete-orphan",
    )
    releases: Mapped[List["Release"]] = relationship(
        "Release",
        back_populates="project",
        cascade="all, delete-orphan",
    )
    webhooks: Mapped[List["Webhook"]] = relationship(
        "Webhook",
        back_populates="project",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Project(id={self.id}, name={self.name}, slug={self.slug})>"


class ProjectTemplate(Base):
    """Reusable build templates."""
    __tablename__ = "project_templates"
    __table_args__ = (
        Index("ix_project_templates_name", "name"),
    )

    id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    framework: Mapped[str] = mapped_column(String(50), nullable=False)
    build_command: Mapped[str] = mapped_column(Text, nullable=False)
    build_env_vars: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_public: Mapped[bool] = mapped_column(default=False, nullable=False)
    created_by_id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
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

    def __repr__(self) -> str:
        return f"<ProjectTemplate(id={self.id}, name={self.name}, framework={self.framework})>"


class BuildTemplate(Base):
    """Build configuration templates per project."""
    __tablename__ = "build_templates"
    __table_args__ = (
        Index("ix_build_templates_project_id", "project_id"),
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
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    environment: Mapped[str] = mapped_column(String(50), default="development", nullable=False)
    build_command: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    build_env_vars: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    artifact_patterns: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="JSON array of glob patterns for artifacts",
    )
    is_default: Mapped[bool] = mapped_column(default=False, nullable=False)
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

    def __repr__(self) -> str:
        return f"<BuildTemplate(id={self.id}, project_id={self.project_id}, name={self.name})>"