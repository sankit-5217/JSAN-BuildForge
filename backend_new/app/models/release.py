"""Release management models."""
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


class ReleaseStatus(str, enum.Enum):
    """Release status states."""
    DRAFT = "DRAFT"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"
    ROLLED_BACK = "ROLLED_BACK"


class Release(Base):
    """Release model."""
    __tablename__ = "releases"
    __table_args__ = (
        UniqueConstraint("project_id", "version", name="uq_project_release_version"),
        Index("ix_releases_project_id_status", "project_id", "status"),
        Index("ix_releases_project_id_created_at", "project_id", "created_at"),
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
    version: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    changelog: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[ReleaseStatus] = mapped_column(
        Enum(ReleaseStatus, native_enum=False),
        default=ReleaseStatus.DRAFT,
        nullable=False,
    )

    # Build reference
    build_id: Mapped[Optional[uuid4]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("builds.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Approval workflow
    required_approvals: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    approvers: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="JSON array of user IDs or emails",
    )
    approved_by: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="JSON array of approver user IDs",
    )
    rejected_by_id: Mapped[Optional[uuid4]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Quality gates
    quality_gate_passed: Mapped[bool] = mapped_column(default=False, nullable=False)
    quality_gate_results: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="JSON of quality gate results",
    )

    # Timing
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    rolled_back_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    rollback_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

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
    project: Mapped["Project"] = relationship("Project", back_populates="releases")
    build: Mapped[Optional["Build"]] = relationship("Build")
    created_by: Mapped["User"] = relationship("User", back_populates="created_releases")
    artifacts: Mapped[List["ReleaseArtifact"]] = relationship(
        "ReleaseArtifact",
        back_populates="release",
        cascade="all, delete-orphan",
    )
    approvals: Mapped[List["ReleaseApproval"]] = relationship(
        "ReleaseApproval",
        back_populates="release",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Release(id={self.id}, project_id={self.project_id}, version={self.version}, status={self.status})>"


class ReleaseArtifact(Base):
    """Artifacts associated with a release."""
    __tablename__ = "release_artifacts"
    __table_args__ = (
        UniqueConstraint("release_id", "artifact_id", name="uq_release_artifact"),
        Index("ix_release_artifacts_release_id", "release_id"),
        Index("ix_release_artifacts_artifact_id", "artifact_id"),
    )

    id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    release_id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("releases.id", ondelete="CASCADE"),
        nullable=False,
    )
    artifact_id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("artifacts.id", ondelete="CASCADE"),
        nullable=False,
    )
    is_primary: Mapped[bool] = mapped_column(default=False, nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    release: Mapped["Release"] = relationship("Release", back_populates="artifacts")
    artifact: Mapped["Artifact"] = relationship("Artifact", back_populates="release_artifacts")

    def __repr__(self) -> str:
        return f"<ReleaseArtifact(release_id={self.release_id}, artifact_id={self.artifact_id})>"


class ReleaseApproval(Base):
    """Release approval records."""
    __tablename__ = "release_approvals"
    __table_args__ = (
        Index("ix_release_approvals_release_id", "release_id"),
        Index("ix_release_approvals_user_id", "user_id"),
    )

    id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    release_id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("releases.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    approved: Mapped[bool] = mapped_column(default=False, nullable=False)
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    release: Mapped["Release"] = relationship("Release", back_populates="approvals")
    user: Mapped["User"] = relationship("User")

    def __repr__(self) -> str:
        return f"<ReleaseApproval(release_id={self.release_id}, user_id={self.user_id}, approved={self.approved})>"


class QualityGateResult(Base):
    """Quality gate check results for releases."""
    __tablename__ = "quality_gate_results"
    __table_args__ = (
        Index("ix_quality_gate_results_release_id", "release_id"),
    )

    id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    release_id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("releases.id", ondelete="CASCADE"),
        nullable=False,
    )
    gate_name: Mapped[str] = mapped_column(String(100), nullable=False)
    gate_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        comment="test, security, performance, manual",
    )
    passed: Mapped[bool] = mapped_column(default=False, nullable=False)
    score: Mapped[Optional[float]] = mapped_column(nullable=True)
    threshold: Mapped[Optional[float]] = mapped_column(nullable=True)
    details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    artifact_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    def __repr__(self) -> str:
        return f"<QualityGateResult(release_id={self.release_id}, gate={self.gate_name}, passed={self.passed})>"