"""Webhook models."""
import enum
from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class WebhookEvent(str, enum.Enum):
    """Events that can trigger webhooks."""
    BUILD_STARTED = "build.started"
    BUILD_SUCCESS = "build.success"
    BUILD_FAILED = "build.failed"
    BUILD_CANCELLED = "build.cancelled"
    BUILD_RETRY = "build.retry"
    RELEASE_CREATED = "release.created"
    RELEASE_PUBLISHED = "release.published"
    RELEASE_APPROVAL_REQUIRED = "release.approval_required"
    RELEASE_APPROVED = "release.approved"
    RELEASE_REJECTED = "release.rejected"
    ARTIFACT_UPLOADED = "artifact.uploaded"
    ARTIFACT_DOWNLOADED = "artifact.downloaded"
    WORKER_REGISTERED = "worker.registered"
    WORKER_ONLINE = "worker.online"
    WORKER_OFFLINE = "worker.offline"
    OTA_PUBLISHED = "ota.published"
    OTA_ROLLOUT_STARTED = "ota.rollout_started"
    OTA_ROLLOUT_COMPLETED = "ota.rollout_completed"
    OTA_ROLLOUT_FAILED = "ota.rollout_failed"
    SECRET_SYNCED = "secret.synced"
    WEBHOOK_TEST = "webhook.test"


class Webhook(Base):
    """Webhook configuration."""
    __tablename__ = "webhooks"
    __table_args__ = (
        Index("ix_webhooks_project_id", "project_id"),
        Index("ix_webhooks_is_active", "is_active"),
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
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    secret: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    events: Mapped[list] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        comment="List of event strings",
    )
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    headers: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    timeout_seconds: Mapped[int] = mapped_column(default=30, nullable=False)
    max_retries: Mapped[int] = mapped_column(default=3, nullable=False)
    last_triggered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    failure_count: Mapped[int] = mapped_column(default=0, nullable=False)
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
    project: Mapped["Project"] = relationship("Project", back_populates="webhooks")
    created_by: Mapped["User"] = relationship("User")
    deliveries: Mapped[list["WebhookDelivery"]] = relationship(
        "WebhookDelivery",
        back_populates="webhook",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Webhook(id={self.id}, name={self.name}, url={self.url})>"


class WebhookDelivery(Base):
    """Webhook delivery records."""
    __tablename__ = "webhook_deliveries"
    __table_args__ = (
        Index("ix_webhook_deliveries_webhook_id", "webhook_id"),
        Index("ix_webhook_deliveries_event", "event"),
        Index("ix_webhook_deliveries_success", "success"),
        Index("ix_webhook_deliveries_created_at", "created_at"),
    )

    id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    webhook_id: Mapped[uuid4] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("webhooks.id", ondelete="CASCADE"),
        nullable=False,
    )
    event: Mapped[str] = mapped_column(String(100), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    attempt: Mapped[int] = mapped_column(default=1, nullable=False)
    success: Mapped[bool] = mapped_column(default=False, nullable=False)
    response_status: Mapped[Optional[int]] = mapped_column(nullable=True)
    response_body: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int] = mapped_column(default=0, nullable=False)
    retry_exhausted: Mapped[bool] = mapped_column(default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    webhook: Mapped["Webhook"] = relationship("Webhook", back_populates="deliveries")

    def __repr__(self) -> str:
        return f"<WebhookDelivery(webhook_id={self.webhook_id}, event={self.event}, success={self.success})>"