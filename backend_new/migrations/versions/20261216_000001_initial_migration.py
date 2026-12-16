"""Initial migration

Revision ID: 000001
Revises:
Create Date: 2026-12-16 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '000001'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ### Create all tables for FastAPI backend ###

    # Create enum types first
    op.execute("CREATE TYPE role_enum AS ENUM ('ADMIN', 'DEVELOPER', 'VIEWER')")
    op.execute("CREATE TYPE project_role_enum AS ENUM ('OWNER', 'ADMIN', 'DEVELOPER', 'VIEWER')")
    op.execute("CREATE TYPE worker_status_enum AS ENUM ('ONLINE', 'OFFLINE', 'BUSY', 'MAINTENANCE')")
    op.execute("CREATE TYPE build_status_enum AS ENUM ('PENDING', 'QUEUED', 'RUNNING', 'SUCCESS', 'FAILED', 'CANCELLED')")
    op.execute("CREATE TYPE build_trigger_enum AS ENUM ('MANUAL', 'PUSH', 'PR', 'SCHEDULED', 'API')")
    op.execute("CREATE TYPE artifact_type_enum AS ENUM ('APK', 'AAB', 'IPA', 'ZIP', 'TAR_GZ', 'OTHER')")
    op.execute("CREATE TYPE release_status_enum AS ENUM ('DRAFT', 'PUBLISHED', 'ARCHIVED')")
    op.execute("CREATE TYPE platform_enum AS ENUM ('android', 'ios', 'web')")
    op.execute("CREATE TYPE ota_status_enum AS ENUM ('DRAFT', 'ACTIVE', 'PAUSED', 'DEPRECATED')")

    # Users table
    op.create_table('users',
        sa.Column('id', sa.TEXT(), nullable=False),
        sa.Column('email', sa.TEXT(), nullable=False),
        sa.Column('name', sa.TEXT(), nullable=True),
        sa.Column('avatar_url', sa.TEXT(), nullable=True),
        sa.Column('provider', sa.TEXT(), server_default=sa.text("'entra'"), nullable=False),
        sa.Column('provider_id', sa.TEXT(), nullable=False),
        sa.Column('role', sa.Enum('ADMIN', 'DEVELOPER', 'VIEWER', name='role_enum', create_type=False), server_default=sa.text("'DEVELOPER'"), nullable=False),
        sa.Column('created_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.PrimaryKeyConstraint('id', name='users_pkey')
    )
    op.create_index('ix_users_email', 'users', ['email'], unique=True)
    op.create_index('ix_users_provider_id', 'users', ['provider_id'], unique=True)

    # Projects table
    op.create_table('projects',
        sa.Column('id', sa.TEXT(), nullable=False),
        sa.Column('name', sa.TEXT(), nullable=False),
        sa.Column('slug', sa.TEXT(), nullable=False),
        sa.Column('description', sa.TEXT(), nullable=True),
        sa.Column('repository', sa.TEXT(), nullable=True),
        sa.Column('branch', sa.TEXT(), server_default=sa.text("'main'"), nullable=False),
        sa.Column('is_active', sa.BOOLEAN(), server_default=sa.text('true'), nullable=False),
        sa.Column('created_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.PrimaryKeyConstraint('id', name='projects_pkey')
    )
    op.create_index('ix_projects_slug', 'projects', ['slug'], unique=True)

    # Project members table
    op.create_table('project_members',
        sa.Column('id', sa.TEXT(), nullable=False),
        sa.Column('user_id', sa.TEXT(), nullable=False),
        sa.Column('project_id', sa.TEXT(), nullable=False),
        sa.Column('role', sa.Enum('OWNER', 'ADMIN', 'DEVELOPER', 'VIEWER', name='project_role_enum', create_type=False), server_default=sa.text("'DEVELOPER'"), nullable=False),
        sa.Column('joined_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name='fk_project_members_project', onupdate='CASCADE', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_project_members_user', onupdate='CASCADE', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='project_members_pkey')
    )
    op.create_index('ix_project_members_user_project', 'project_members', ['user_id', 'project_id'], unique=True)

    # Workers table
    op.create_table('workers',
        sa.Column('id', sa.TEXT(), nullable=False),
        sa.Column('name', sa.TEXT(), nullable=False),
        sa.Column('status', sa.Enum('ONLINE', 'OFFLINE', 'BUSY', 'MAINTENANCE', name='worker_status_enum', create_type=False), server_default=sa.text("'OFFLINE'"), nullable=False),
        sa.Column('last_seen', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('capabilities', postgresql.ARRAY(sa.TEXT()), nullable=True),
        sa.Column('max_parallel', sa.INTEGER(), server_default=sa.text('1'), nullable=False),
        sa.Column('current_load', sa.INTEGER(), server_default=sa.text('0'), nullable=False),
        sa.Column('created_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.PrimaryKeyConstraint('id', name='workers_pkey')
    )
    op.create_index('ix_workers_name', 'workers', ['name'], unique=True)

    # Builds table
    op.create_table('builds',
        sa.Column('id', sa.TEXT(), nullable=False),
        sa.Column('project_id', sa.TEXT(), nullable=False),
        sa.Column('number', sa.INTEGER(), nullable=False),
        sa.Column('status', sa.Enum('PENDING', 'QUEUED', 'RUNNING', 'SUCCESS', 'FAILED', 'CANCELLED', name='build_status_enum', create_type=False), server_default=sa.text("'PENDING'"), nullable=False),
        sa.Column('trigger', sa.Enum('MANUAL', 'PUSH', 'PR', 'SCHEDULED', 'API', name='build_trigger_enum', create_type=False), server_default=sa.text("'MANUAL'"), nullable=False),
        sa.Column('branch', sa.TEXT(), nullable=False),
        sa.Column('commit_sha', sa.TEXT(), nullable=False),
        sa.Column('commit_msg', sa.TEXT(), nullable=True),
        sa.Column('triggered_by_id', sa.TEXT(), nullable=False),
        sa.Column('worker_id', sa.TEXT(), nullable=True),
        sa.Column('started_at', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('finished_at', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('duration', sa.INTEGER(), nullable=True),
        sa.Column('error', sa.TEXT(), nullable=True),
        sa.Column('logs', sa.TEXT(), nullable=True),
        sa.Column('queued_at', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('created_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name='fk_builds_project', onupdate='CASCADE', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['triggered_by_id'], ['users.id'], name='fk_builds_triggered_by', onupdate='CASCADE', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['worker_id'], ['workers.id'], name='fk_builds_worker', onupdate='CASCADE', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name='builds_pkey')
    )
    op.create_index('ix_builds_project_status', 'builds', ['project_id', 'status'])
    op.create_index('ix_builds_project_number', 'builds', ['project_id', 'number'], unique=True)
    op.create_index('ix_builds_project_created', 'builds', ['project_id', 'created_at'])

    # Artifacts table
    op.create_table('artifacts',
        sa.Column('id', sa.TEXT(), nullable=False),
        sa.Column('project_id', sa.TEXT(), nullable=False),
        sa.Column('build_id', sa.TEXT(), nullable=False),
        sa.Column('name', sa.TEXT(), nullable=False),
        sa.Column('type', sa.Enum('APK', 'AAB', 'IPA', 'ZIP', 'TAR_GZ', 'OTHER', name='artifact_type_enum', create_type=False), nullable=False),
        sa.Column('file_path', sa.TEXT(), nullable=False),
        sa.Column('file_size', sa.BIGINT(), nullable=False),
        sa.Column('checksum', sa.TEXT(), nullable=False),
        sa.Column('uploaded_by_id', sa.TEXT(), nullable=False),
        sa.Column('created_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['build_id'], ['builds.id'], name='fk_artifacts_build', onupdate='CASCADE', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name='fk_artifacts_project', onupdate='CASCADE', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['uploaded_by_id'], ['users.id'], name='fk_artifacts_uploaded_by', onupdate='CASCADE', ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id', name='artifacts_pkey')
    )
    op.create_index('ix_artifacts_project_created', 'artifacts', ['project_id', 'created_at'])
    op.create_index('ix_artifacts_build_id', 'artifacts', ['build_id'])

    # Releases table
    op.create_table('releases',
        sa.Column('id', sa.TEXT(), nullable=False),
        sa.Column('project_id', sa.TEXT(), nullable=False),
        sa.Column('version', sa.TEXT(), nullable=False),
        sa.Column('title', sa.TEXT(), nullable=True),
        sa.Column('changelog', sa.TEXT(), nullable=True),
        sa.Column('status', sa.Enum('DRAFT', 'PUBLISHED', 'ARCHIVED', name='release_status_enum', create_type=False), server_default=sa.text("'DRAFT'"), nullable=False),
        sa.Column('published_at', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('created_by_id', sa.TEXT(), nullable=False),
        sa.Column('created_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name='fk_releases_created_by', onupdate='CASCADE', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name='fk_releases_project', onupdate='CASCADE', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='releases_pkey')
    )
    op.create_index('ix_releases_project_version', 'releases', ['project_id', 'version'], unique=True)
    op.create_index('ix_releases_project_created', 'releases', ['project_id', 'created_at'])

    # Release artifacts table
    op.create_table('release_artifacts',
        sa.Column('id', sa.TEXT(), nullable=False),
        sa.Column('release_id', sa.TEXT(), nullable=False),
        sa.Column('artifact_id', sa.TEXT(), nullable=False),
        sa.Column('created_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['artifact_id'], ['artifacts.id'], name='fk_release_artifacts_artifact', onupdate='CASCADE', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['release_id'], ['releases.id'], name='fk_release_artifacts_release', onupdate='CASCADE', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='release_artifacts_pkey')
    )
    op.create_index('ix_release_artifacts_release_artifact', 'release_artifacts', ['release_id', 'artifact_id'], unique=True)

    # Audit logs table
    op.create_table('audit_logs',
        sa.Column('id', sa.TEXT(), nullable=False),
        sa.Column('user_id', sa.TEXT(), nullable=False),
        sa.Column('action', sa.TEXT(), nullable=False),
        sa.Column('entity', sa.TEXT(), nullable=False),
        sa.Column('entity_id', sa.TEXT(), nullable=False),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('ip_address', sa.TEXT(), nullable=True),
        sa.Column('user_agent', sa.TEXT(), nullable=True),
        sa.Column('created_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_audit_logs_user', onupdate='CASCADE', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='audit_logs_pkey')
    )
    op.create_index('ix_audit_logs_user_created', 'audit_logs', ['user_id', 'created_at'])
    op.create_index('ix_audit_logs_entity', 'audit_logs', ['entity', 'entity_id'])

    # API keys table
    op.create_table('api_keys',
        sa.Column('id', sa.TEXT(), nullable=False),
        sa.Column('user_id', sa.TEXT(), nullable=False),
        sa.Column('name', sa.TEXT(), nullable=False),
        sa.Column('key_hash', sa.TEXT(), nullable=False),
        sa.Column('prefix', sa.TEXT(), nullable=False),
        sa.Column('last_used_at', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('expires_at', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('created_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_api_keys_user', onupdate='CASCADE', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='api_keys_pkey')
    )
    op.create_index('ix_api_keys_user_id', 'api_keys', ['user_id'])
    op.create_index('ix_api_keys_key_hash', 'api_keys', ['key_hash'], unique=True)

    # Secrets table
    op.create_table('secrets',
        sa.Column('id', sa.TEXT(), nullable=False),
        sa.Column('project_id', sa.TEXT(), nullable=False),
        sa.Column('key', sa.TEXT(), nullable=False),
        sa.Column('value_ref', sa.TEXT(), nullable=False),
        sa.Column('description', sa.TEXT(), nullable=True),
        sa.Column('created_by_id', sa.TEXT(), nullable=False),
        sa.Column('created_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name='fk_secrets_created_by', onupdate='CASCADE', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name='fk_secrets_project', onupdate='CASCADE', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='secrets_pkey')
    )
    op.create_index('ix_secrets_project_key', 'secrets', ['project_id', 'key'], unique=True)

    # OTA updates table
    op.create_table('ota_updates',
        sa.Column('id', sa.TEXT(), nullable=False),
        sa.Column('project_id', sa.TEXT(), nullable=False),
        sa.Column('build_id', sa.TEXT(), nullable=False),
        sa.Column('release_id', sa.TEXT(), nullable=True),
        sa.Column('platform', sa.Enum('android', 'ios', 'web', name='platform_enum', create_type=False), nullable=False),
        sa.Column('version', sa.TEXT(), nullable=False),
        sa.Column('build_number', sa.INTEGER(), nullable=False),
        sa.Column('min_os_version', sa.TEXT(), nullable=True),
        sa.Column('mandatory', sa.BOOLEAN(), server_default=sa.text('false'), nullable=False),
        sa.Column('rollout_percentage', sa.INTEGER(), server_default=sa.text('100'), nullable=False),
        sa.Column('status', sa.Enum('DRAFT', 'ACTIVE', 'PAUSED', 'DEPRECATED', name='ota_status_enum', create_type=False), server_default=sa.text("'DRAFT'"), nullable=False),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('created_by_id', sa.TEXT(), nullable=False),
        sa.Column('created_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['build_id'], ['builds.id'], name='fk_ota_updates_build', onupdate='CASCADE', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name='fk_ota_updates_created_by', onupdate='CASCADE', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name='fk_ota_updates_project', onupdate='CASCADE', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['release_id'], ['releases.id'], name='fk_ota_updates_release', onupdate='CASCADE', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name='ota_updates_pkey')
    )
    op.create_index('ix_ota_updates_project_platform', 'ota_updates', ['project_id', 'platform'])

    # Notifications table
    op.create_table('notifications',
        sa.Column('id', sa.TEXT(), nullable=False),
        sa.Column('user_id', sa.TEXT(), nullable=False),
        sa.Column('type', sa.TEXT(), nullable=False),
        sa.Column('title', sa.TEXT(), nullable=False),
        sa.Column('message', sa.TEXT(), nullable=False),
        sa.Column('data', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('read', sa.BOOLEAN(), server_default=sa.text('false'), nullable=False),
        sa.Column('read_at', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('created_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='fk_notifications_user', onupdate='CASCADE', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='notifications_pkey')
    )
    op.create_index('ix_notifications_user_read', 'notifications', ['user_id', 'read'])
    op.create_index('ix_notifications_user_created', 'notifications', ['user_id', 'created_at'])

    # Webhooks table
    op.create_table('webhooks',
        sa.Column('id', sa.TEXT(), nullable=False),
        sa.Column('project_id', sa.TEXT(), nullable=False),
        sa.Column('name', sa.TEXT(), nullable=False),
        sa.Column('url', sa.TEXT(), nullable=False),
        sa.Column('secret', sa.TEXT(), nullable=True),
        sa.Column('events', postgresql.ARRAY(sa.TEXT()), nullable=False),
        sa.Column('active', sa.BOOLEAN(), server_default=sa.text('true'), nullable=False),
        sa.Column('last_triggered_at', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('failure_count', sa.INTEGER(), server_default=sa.text('0'), nullable=False),
        sa.Column('created_by_id', sa.TEXT(), nullable=False),
        sa.Column('created_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name='fk_webhooks_created_by', onupdate='CASCADE', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], name='fk_webhooks_project', onupdate='CASCADE', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='webhooks_pkey')
    )
    op.create_index('ix_webhooks_project_id', 'webhooks', ['project_id'])

    # Webhook deliveries table
    op.create_table('webhook_deliveries',
        sa.Column('id', sa.TEXT(), nullable=False),
        sa.Column('webhook_id', sa.TEXT(), nullable=False),
        sa.Column('event', sa.TEXT(), nullable=False),
        sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('response_status', sa.INTEGER(), nullable=True),
        sa.Column('response_body', sa.TEXT(), nullable=True),
        sa.Column('error', sa.TEXT(), nullable=True),
        sa.Column('attempt', sa.INTEGER(), server_default=sa.text('1'), nullable=False),
        sa.Column('delivered_at', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('created_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['webhook_id'], ['webhooks.id'], name='fk_webhook_deliveries_webhook', onupdate='CASCADE', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='webhook_deliveries_pkey')
    )
    op.create_index('ix_webhook_deliveries_webhook_created', 'webhook_deliveries', ['webhook_id', 'created_at'])


def downgrade() -> None:
    # Drop all tables in reverse order
    op.drop_table('webhook_deliveries')
    op.drop_table('webhooks')
    op.drop_table('notifications')
    op.drop_table('ota_updates')
    op.drop_table('secrets')
    op.drop_table('api_keys')
    op.drop_table('audit_logs')
    op.drop_table('release_artifacts')
    op.drop_table('releases')
    op.drop_table('artifacts')
    op.drop_table('builds')
    op.drop_table('workers')
    op.drop_table('project_members')
    op.drop_table('projects')
    op.drop_table('users')

    # Drop enums
    op.execute("DROP TYPE IF EXISTS ota_status_enum")
    op.execute("DROP TYPE IF EXISTS platform_enum")
    op.execute("DROP TYPE IF EXISTS release_status_enum")
    op.execute("DROP TYPE IF EXISTS artifact_type_enum")
    op.execute("DROP TYPE IF EXISTS build_trigger_enum")
    op.execute("DROP TYPE IF EXISTS build_status_enum")
    op.execute("DROP TYPE IF EXISTS worker_status_enum")
    op.execute("DROP TYPE IF EXISTS project_role_enum")
    op.execute("DROP TYPE IF EXISTS role_enum")