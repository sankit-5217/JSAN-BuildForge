"""OTA (Over-The-Air) update models."""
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


class OTAStatus(str, enum.Enum):
    """OTA update status."""
    DRAFT = "draft"
    PUBLISHED = "published"
    DEPRECATED = "deprecated"
    ARCHIVED = "archived"


class OTARolloutStatus(str, enum.Enum):
    """OTA rollout status."""
    DRAFT = "DRAFT"
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"
    ROLLED_BACK = "ROLLED_BACK"
    FAILED = "FAILED"


class OTAPlatform(str, enum.Enum):
    """Target platform for OTA update."""
    ANDROID = "android"
    IOS = "ios"
    BOTH = "both"


class OTAUpdate(Base):
    """OTA update manifest."""
    __tablename__ = "ota_updates"
    __table_args__ = (
        Index("ix_ota_updates_project_id", "project_id"),
        Index("ix_ota_updates_version", "version"),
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
    release_id: Mapped[Optional[uuid4]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("releases.id", ondelete="SET NULL"),
        nullable=True,
    )
    version: Mapped[str] = mapped_column(String(50), nullable=False)
    build_number: Mapped[int] = mapped_column(Integer, nullable=False)
    platform: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        comment="android, ios, both",
    )
    title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    changelog: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Artifact references
    artifact_id: Mapped[Optional[uuid4]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("artifacts.id", ondelete="SET NULL"),
        nullable=True,
    )
    download_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    checksum_sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    file_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Update metadata
    min_app_version: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    max_app_version: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    is_mandatory: Mapped[bool] = mapped_column(default=False, nullable=False)
    rollout_percentage: Mapped[int] = mapped_column(Integer, default=100, nullable=False)

    # Status
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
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
    release: Mapped[Optional["Release"]] = relationship("Release")
    artifact: Mapped[Optional["Artifact"]] = relationship("Artifact")
    created_by: Mapped["User"] = relationship("User")
    rollouts: Mapped[List["OTARollout"]] = relationship(
        "OTARollout",
        back_populates="ota_update",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<OTAUpdate(id={self.id}, version={self.version}, platform={self.platform})>"


class OTARollout(Base):
    """Staged rollout configuration for OTA updates."""
    __tablename__ = "ota_rollouts"
    __table_args__ = (
        Index("ix_ota_rollouts_update_id", "ota_update_id"),
        Index("ix_ota_rollouts_status", "status"),
    )

    id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    ota_update_id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ota_updates.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[OTARolloutStatus] = mapped_column(
        Enum(OTARolloutStatus, native_enum=False),
        default=OTARolloutStatus.DRAFT,
        nullable=False,
    )

    # Targeting
    target_percentage: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    target_groups: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="JSON array of group identifiers",
    )
    target_versions: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="JSON array of app versions to target",
    )
    excluded_versions: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="JSON array of app versions to exclude",
    )

    # Schedule
    start_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    end_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Progress
    devices_reached: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    devices_updated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    devices_failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Rollback
    rolled_back_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    rollback_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    previous_rollout_id: Mapped[Optional[uuid4]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ota_rollouts.id", ondelete="SET NULL"),
        nullable=True,
    )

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
    ota_update: Mapped["OTAUpdate"] = relationship("OTAUpdate", back_populates="rollouts")
    created_by: Mapped["User"] = relationship("User")
    previous_rollout: Mapped[Optional["OTARollout"]] = relationship("OTARollout", remote_side=[id])

    def __repr__(self) -> str:
        return f"<OTARollout(id={self.id}, update_id={self.ota_update_id}, status={self.status}, %={self.target_percentage})>"


class OTADeviceStatus(Base):
    """Track OTA update status per device."""
    __tablename__ = "ota_device_status"
    __table_args__ = (
        Index("ix_ota_device_status_rollout_id", "rollout_id"),
        Index("ix_ota_device_status_device_id", "device_id"),
        Index("ix_ota_device_status_status", "status"),
    )

    id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    rollout_id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ota_rollouts.id", ondelete="CASCADE"),
        nullable=False,
    )
    device_id: Mapped[str] = mapped_column(String(255), nullable=False)
    device_model: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    os_version: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    app_version: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        nullable=False,
        comment="pending, downloading, installing, completed, failed, rolled_back",
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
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
        return f"<OTADeviceStatus(device={self.device_id}, rollout={self.rollout_id}, status={self.status})>"