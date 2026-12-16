"""Models package."""
from app.models.user import User, GlobalRole, ProjectRole, ProjectMember, ApiKey
from app.models.project import Project, ProjectTemplate, BuildTemplate
from app.models.build import Build, BuildLog, BuildStatus, BuildTrigger, BuildEnvironment, Worker, WorkerStatus, WorkerCapability, WorkerMetric
from app.models.artifact import Artifact, ArtifactType, DownloadLink, DownloadAccessLog, QRCode, BrandedDownloadPage
from app.models.release import (
    Release,
    ReleaseStatus,
    ReleaseArtifact,
    ReleaseApproval,
    QualityGateResult,
)
from app.models.audit import AuditLog
from app.models.secrets import SecretReference, SecretType, SigningCredential
from app.models.ota import OTAUpdate, OTARollout, OTADeviceStatus, OTARolloutStatus, OTAStatus, OTAPlatform
from app.models.notification import Notification, NotificationChannel, NotificationEvent, NotificationType, NotificationPreference, PlatformSetting
from app.models.webhook import Webhook, WebhookDelivery, WebhookEvent

__all__ = [
    # User
    "User",
    "GlobalRole",
    "ProjectRole",
    "ProjectMember",
    "ApiKey",
    # Project
    "Project",
    "ProjectTemplate",
    "BuildTemplate",
    # Build
    "Build",
    "BuildLog",
    "BuildStatus",
    "BuildTrigger",
    "Worker",
    "WorkerStatus",
    "WorkerCapability",
    "WorkerMetric",
    "BuildEnvironment",
    # Artifact
    "Artifact",
    "ArtifactType",
    "DownloadLink",
    "DownloadAccessLog",
    "QRCode",
    "BrandedDownloadPage",
    # Release
    "Release",
    "ReleaseStatus",
    "ReleaseArtifact",
    "ReleaseApproval",
    "QualityGateResult",
    # Audit
    "AuditLog",
    # Secrets
    "SecretReference",
    "SecretType",
    "SigningCredential",
    # OTA
    "OTAUpdate",
    "OTARollout",
    "OTADeviceStatus",
    "OTARolloutStatus",
    "OTAStatus",
    "OTAPlatform",
    # Notification
    "Notification",
    "NotificationChannel",
    "NotificationEvent",
    "NotificationType",
    "NotificationPreference",
    "PlatformSetting",
    # Webhook
    "Webhook",
    "WebhookDelivery",
    "WebhookEvent",
]