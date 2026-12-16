"""OpenBao/Vault secret management service."""
import os
from typing import Any, Dict, List, Optional

import hvac
from hvac.exceptions import VaultError

from app.core.config import settings


class OpenBaoService:
    """Service for interacting with OpenBao/Vault for secret management."""

    def __init__(self):
        self.client: Optional[hvac.Client] = None
        self._initialized = False

    def initialize(self) -> bool:
        """Initialize the OpenBao client."""
        if not settings.OPENBAO_URL or not settings.OPENBAO_TOKEN:
            return False

        try:
            self.client = hvac.Client(
                url=settings.OPENBAO_URL,
                token=settings.OPENBAO_TOKEN,
                namespace=settings.OPENBAO_NAMESPACE,
            )
            self._initialized = self.client.is_authenticated()
            return self._initialized
        except Exception:
            self._initialized = False
            return False

    def is_available(self) -> bool:
        """Check if OpenBao is available."""
        return self._initialized and self.client is not None

    def read_secret(self, path: str, key: str) -> Optional[str]:
        """Read a secret value from OpenBao."""
        if not self.is_available():
            return None

        try:
            # KV v2 secret engine
            mount_path = settings.OPENBAO_MOUNT_PATH
            response = self.client.secrets.kv.v2.read_secret_version(
                path=path,
                mount_point=mount_path,
            )
            return response["data"]["data"].get(key)
        except VaultError:
            return None

    def read_secret_dict(self, path: str) -> Optional[Dict[str, Any]]:
        """Read all keys from a secret path."""
        if not self.is_available():
            return None

        try:
            mount_path = settings.OPENBAO_MOUNT_PATH
            response = self.client.secrets.kv.v2.read_secret_version(
                path=path,
                mount_point=mount_path,
            )
            return response["data"]["data"]
        except VaultError:
            return None

    def write_secret(self, path: str, data: Dict[str, Any]) -> bool:
        """Write a secret to OpenBao."""
        if not self.is_available():
            return False

        try:
            mount_path = settings.OPENBAO_MOUNT_PATH
            self.client.secrets.kv.v2.create_or_update_secret(
                path=path,
                secret=data,
                mount_point=mount_path,
            )
            return True
        except VaultError:
            return False

    def delete_secret(self, path: str) -> bool:
        """Delete a secret from OpenBao."""
        if not self.is_available():
            return False

        try:
            mount_path = settings.OPENBAO_MOUNT_PATH
            self.client.secrets.kv.v2.delete_metadata_and_all_versions(
                path=path,
                mount_point=mount_path,
            )
            return True
        except VaultError:
            return False

    def list_secrets(self, path: str) -> List[str]:
        """List secret keys at a path."""
        if not self.is_available():
            return []

        try:
            mount_path = settings.OPENBAO_MOUNT_PATH
            response = self.client.secrets.kv.v2.list_secrets(
                path=path,
                mount_point=mount_path,
            )
            return response["data"]["keys"]
        except VaultError:
            return []

    def get_secret_path_for_project(self, project_id: str, secret_type: str) -> str:
        """Generate a standard secret path for a project."""
        return f"projects/{project_id}/{secret_type}"

    # Convenience methods for common secret types
    def get_android_keystore(self, project_id: str) -> Optional[Dict[str, str]]:
        """Get Android keystore secrets."""
        path = self.get_secret_path_for_project(project_id, "android/keystore")
        return self.read_secret_dict(path)

    def get_ios_certificate(self, project_id: str) -> Optional[Dict[str, str]]:
        """Get iOS certificate secrets."""
        path = self.get_secret_path_for_project(project_id, "ios/certificate")
        return self.read_secret_dict(path)

    def get_ios_provisioning_profile(self, project_id: str) -> Optional[Dict[str, str]]:
        """Get iOS provisioning profile secrets."""
        path = self.get_secret_path_for_project(project_id, "ios/provisioning_profile")
        return self.read_secret_dict(path)

    def get_repository_credentials(self, project_id: str) -> Optional[Dict[str, str]]:
        """Get repository credentials."""
        path = self.get_secret_path_for_project(project_id, "repository")
        return self.read_secret_dict(path)


# Global instance
openbao_service = OpenBaoService()


# Fallback to environment variables for development
def get_secret_from_env(prefix: str, key: str) -> Optional[str]:
    """Get secret from environment variable (fallback for dev)."""
    env_key = f"{prefix}_{key}".upper()
    return os.getenv(env_key)