"""Build and worker models."""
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
    ARRAY,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class BuildStatus(str, enum.Enum):
    """Build status states."""
    PENDING = "PENDING"
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class BuildTrigger(str, enum.Enum):
    """What triggered the build."""
    MANUAL = "MANUAL"
    PUSH = "PUSH"
    PULL_REQUEST = "PULL_REQUEST"
    SCHEDULED = "SCHEDULED"
    API = "API"
    RETRY = "RETRY"
    EXPO_FALLBACK = "EXPO_FALLBACK"


class BuildEnvironment(str, enum.Enum):
    """Build target environment."""
    DEVELOPMENT = "development"
    TESTING = "testing"
    UAT = "uat"
    PRODUCTION = "production"


class Build(Base):
    """Build model."""
    __tablename__ = "builds"
    __table_args__ = (
        UniqueConstraint("project_id", "number", name="uq_project_build_number"),
        Index("ix_builds_project_id_status", "project_id", "status"),
        Index("ix_builds_project_id_created_at", "project_id", "created_at"),
        Index("ix_builds_triggered_by_id", "triggered_by_id"),
        Index("ix_builds_worker_id", "worker_id"),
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
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[BuildStatus] = mapped_column(
        Enum(BuildStatus, native_enum=False),
        default=BuildStatus.PENDING,
        nullable=False,
    )
    trigger: Mapped[BuildTrigger] = mapped_column(
        Enum(BuildTrigger, native_enum=False),
        default=BuildTrigger.MANUAL,
        nullable=False,
    )
    environment: Mapped[BuildEnvironment] = mapped_column(
        Enum(BuildEnvironment, native_enum=False),
        default=BuildEnvironment.DEVELOPMENT,
        nullable=False,
    )
    branch: Mapped[str] = mapped_column(String(255), nullable=False)
    commit_sha: Mapped[str] = mapped_column(String(64), nullable=False)
    commit_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    commit_author: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    pr_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    pr_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    triggered_by_id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=False,
    )
    build_template_id: Mapped[Optional[uuid4]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("build_templates.id", ondelete="SET NULL"),
        nullable=True,
    )
    worker_id: Mapped[Optional[uuid4]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workers.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Timing
    queued_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Error info
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Version info
    version_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    version_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Expo fallback
    expo_build_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    expo_build_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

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
    project: Mapped["Project"] = relationship("Project", back_populates="builds")
    triggered_by: Mapped["User"] = relationship("User", back_populates="triggered_builds")
    artifacts: Mapped[List["Artifact"]] = relationship(
        "Artifact",
        back_populates="build",
        cascade="all, delete-orphan",
    )
    logs: Mapped[List["BuildLog"]] = relationship(
        "BuildLog",
        back_populates="build",
        cascade="all, delete-orphan",
        order_by="BuildLog.sequence",
    )
    worker: Mapped[Optional["Worker"]] = relationship("Worker", back_populates="builds")

    def __repr__(self) -> str:
        return f"<Build(id={self.id}, project_id={self.project_id}, number={self.number}, status={self.status})>"


class BuildLog(Base):
    """Build log chunks for real-time streaming."""
    __tablename__ = "build_logs"
    __table_args__ = (
        Index("ix_build_logs_build_id_sequence", "build_id", "sequence"),
        Index("ix_build_logs_build_id_timestamp", "build_id", "timestamp"),
    )

    id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    build_id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("builds.id", ondelete="CASCADE"),
        nullable=False,
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    level: Mapped[str] = mapped_column(String(20), default="INFO", nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_sensitive: Mapped[bool] = mapped_column(default=False, nullable=False)

    # Relationships
    build: Mapped["Build"] = relationship("Build", back_populates="logs")

    def __repr__(self) -> str:
        return f"<BuildLog(build_id={self.build_id}, seq={self.sequence}, level={self.level})>"


class WorkerStatus(str, enum.Enum):
    """Worker status states."""
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"
    BUSY = "BUSY"
    MAINTENANCE = "MAINTENANCE"
    ERROR = "ERROR"


class WorkerCapability(str, enum.Enum):
    """Worker capabilities."""
    ANDROID = "android"
    IOS = "ios"
    DOCKER = "docker"
    FLUTTER = "flutter"
    REACT_NATIVE = "react_native"
    EXPO = "expo"


class Worker(Base):
    """Build worker model."""
    __tablename__ = "workers"
    __table_args__ = (
        Index("ix_workers_status", "status"),
        Index("ix_workers_name", "name", unique=True),
    )

    id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    status: Mapped[WorkerStatus] = mapped_column(
        Enum(WorkerStatus, native_enum=False),
        default=WorkerStatus.OFFLINE,
        nullable=False,
    )
    capabilities: Mapped[List[WorkerCapability]] = mapped_column(
        ARRAY(String(50)),
        default=list,
        nullable=False,
        comment="Array of capability strings",
    )
    max_parallel: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    current_load: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # System info
    hostname: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    os: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    architecture: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    cpu_cores: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    memory_gb: Mapped[Optional[float]] = mapped_column(nullable=True)
    disk_gb: Mapped[Optional[float]] = mapped_column(nullable=True)

    # Version info
    agent_version: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    supported_frameworks: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Heartbeat
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_heartbeat_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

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
    builds: Mapped[List["Build"]] = relationship("Build", back_populates="worker")
    metrics: Mapped[List["WorkerMetric"]] = relationship(
        "WorkerMetric",
        back_populates="worker",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Worker(id={self.id}, name={self.name}, status={self.status}, load={self.current_load}/{self.max_parallel})>"


class WorkerMetric(Base):
    """Worker resource metrics over time."""
    __tablename__ = "worker_metrics"
    __table_args__ = (
        Index("ix_worker_metrics_worker_id_timestamp", "worker_id", "timestamp"),
    )

    id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    worker_id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workers.id", ondelete="CASCADE"),
        nullable=False,
    )
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    cpu_percent: Mapped[Optional[float]] = mapped_column(nullable=True)
    memory_percent: Mapped[Optional[float]] = mapped_column(nullable=True)
    disk_percent: Mapped[Optional[float]] = mapped_column(nullable=True)
    network_rx_mb: Mapped[Optional[float]] = mapped_column(nullable=True)
    network_tx_mb: Mapped[Optional[float]] = mapped_column(nullable=True)
    active_builds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Relationships
    worker: Mapped["Worker"] = relationship("Worker", back_populates="metrics")

    def __repr__(self) -> str:
        return f"<WorkerMetric(worker_id={self.worker_id}, cpu={self.cpu_percent}%, mem={self.memory_percent}%)>"