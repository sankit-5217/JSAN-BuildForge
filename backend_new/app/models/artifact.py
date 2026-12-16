"""Artifact and download models."""
import enum
from datetime import datetime
from typing import List, Optional
from uuid import uuid4

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class ArtifactType(str, enum.Enum):
    """Artifact types."""
    APK = "APK"
    AAB = "AAB"
    IPA = "IPA"
    ZIP = "ZIP"
    TAR_GZ = "TAR_GZ"
    BUILD_REPORT = "BUILD_REPORT"
    TEST_REPORT = "TEST_REPORT"
    SECURITY_REPORT = "SECURITY_REPORT"
    OTA_MANIFEST = "OTA_MANIFEST"
    OTHER = "OTHER"


class Artifact(Base):
    """Build artifact model."""
    __tablename__ = "artifacts"
    __table_args__ = (
        Index("ix_artifacts_project_id_created_at", "project_id", "created_at"),
        Index("ix_artifacts_build_id", "build_id"),
        Index("ix_artifacts_type", "type"),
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
    build_id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("builds.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    type: Mapped[ArtifactType] = mapped_column(
        Enum(ArtifactType, native_enum=False),
        nullable=False,
    )
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_size: Mapped[int] = mapped_column(nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    mime_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Metadata
    version_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    version_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    bundle_identifier: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Storage
    storage_provider: Mapped[str] = mapped_column(String(50), default="s3", nullable=False)
    storage_bucket: Mapped[str] = mapped_column(String(100), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    storage_region: Mapped[str] = mapped_column(String(50), nullable=False)

    uploaded_by_id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    project: Mapped["Project"] = relationship("Project", back_populates="artifacts")
    build: Mapped["Build"] = relationship("Build", back_populates="artifacts")
    uploaded_by: Mapped["User"] = relationship("User", back_populates="uploaded_artifacts")
    release_artifacts: Mapped[List["ReleaseArtifact"]] = relationship(
        "ReleaseArtifact",
        back_populates="artifact",
        cascade="all, delete-orphan",
    )
    download_links: Mapped[List["DownloadLink"]] = relationship(
        "DownloadLink",
        back_populates="artifact",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Artifact(id={self.id}, name={self.name}, type={self.type}, size={self.file_size})>"


class DownloadLink(Base):
    """Secure download links for artifacts."""
    __tablename__ = "download_links"
    __table_args__ = (
        Index("ix_download_links_token", "token", unique=True),
        Index("ix_download_links_artifact_id", "artifact_id"),
        Index("ix_download_links_expires_at", "expires_at"),
    )

    id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    artifact_id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("artifacts.id", ondelete="CASCADE"),
        nullable=False,
    )
    token: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    password_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    max_downloads: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    download_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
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
    last_accessed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    artifact: Mapped["Artifact"] = relationship("Artifact", back_populates="download_links")
    access_logs: Mapped[List["DownloadAccessLog"]] = relationship(
        "DownloadAccessLog",
        back_populates="download_link",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<DownloadLink(id={self.id}, artifact_id={self.artifact_id}, token={self.token[:8]}...)>"


class DownloadAccessLog(Base):
    """Audit log for artifact downloads."""
    __tablename__ = "download_access_logs"
    __table_args__ = (
        Index("ix_download_access_logs_link_id", "download_link_id"),
        Index("ix_download_access_logs_timestamp", "timestamp"),
    )

    id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    download_link_id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("download_links.id", ondelete="CASCADE"),
        nullable=False,
    )
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    success: Mapped[bool] = mapped_column(default=True, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    download_link: Mapped["DownloadLink"] = relationship("DownloadLink", back_populates="access_logs")

    def __repr__(self) -> str:
        return f"<DownloadAccessLog(link_id={self.download_link_id}, success={self.success})>"


class QRCode(Base):
    """QR codes for download links."""
    __tablename__ = "qr_codes"
    __table_args__ = (
        Index("ix_qr_codes_download_link_id", "download_link_id"),
    )

    id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    download_link_id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("download_links.id", ondelete="CASCADE"),
        nullable=False,
    )
    image_data: Mapped[bytes] = mapped_column(nullable=False)
    image_format: Mapped[str] = mapped_column(String(10), default="PNG", nullable=False)
    size: Mapped[int] = mapped_column(Integer, default=256, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    def __repr__(self) -> str:
        return f"<QRCode(id={self.id}, link_id={self.download_link_id})>"


class BrandedDownloadPage(Base):
    """Custom branded download pages per project."""
    __tablename__ = "branded_download_pages"
    __table_args__ = (
        Index("ix_branded_download_pages_project_id", "project_id", unique=True),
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
    title: Mapped[str] = mapped_column(String(200), default="BuildForge Downloads", nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    logo_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    background_color: Mapped[str] = mapped_column(String(7), default="#1a1a2e", nullable=False)
    primary_color: Mapped[str] = mapped_column(String(7), default="#00d4aa", nullable=False)
    custom_css: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    show_qr_codes: Mapped[bool] = mapped_column(default=True, nullable=False)
    show_checksums: Mapped[bool] = mapped_column(default=True, nullable=False)
    password_protected: Mapped[bool] = mapped_column(default=False, nullable=False)
    page_password_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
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
        return f"<BrandedDownloadPage(project_id={self.project_id})>"