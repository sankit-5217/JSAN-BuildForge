"""S3/MinIO storage service for artifacts."""
import hashlib
import mimetypes
from datetime import datetime, timedelta, timezone
from typing import BinaryIO, Optional
from uuid import uuid4

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.config import settings


class StorageService:
    """Service for managing artifact storage in S3/MinIO."""

    def __init__(self):
        self.s3_client = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL,
            aws_access_key_id=settings.S3_ACCESS_KEY,
            aws_secret_access_key=settings.S3_SECRET_KEY,
            region_name=settings.S3_REGION,
            config=Config(signature_version="s3v4"),
        )
        self.bucket = settings.S3_BUCKET
        self._bucket_checked = False

    def _ensure_bucket_exists(self) -> None:
        """Create bucket if it doesn't exist."""
        if self._bucket_checked:
            return
        try:
            self.s3_client.head_bucket(Bucket=self.bucket)
            self._bucket_checked = True
        except ClientError as e:
            if e.response["Error"]["Code"] == "404":
                self.s3_client.create_bucket(Bucket=self.bucket)
                self._bucket_checked = True
            else:
                raise

    def _ensure_bucket_exists(self) -> None:
        """Create bucket if it doesn't exist."""
        try:
            self.s3_client.head_bucket(Bucket=self.bucket)
        except ClientError as e:
            if e.response["Error"]["Code"] == "404":
                self.s3_client.create_bucket(Bucket=self.bucket)
            else:
                raise

    def generate_storage_key(self, project_id: str, build_id: str, filename: str) -> str:
        """Generate a unique storage key for an artifact."""
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        unique_id = str(uuid4())[:8]
        return f"projects/{project_id}/builds/{build_id}/{timestamp}_{unique_id}_{filename}"

    def calculate_checksum(self, file_obj: BinaryIO) -> str:
        """Calculate SHA256 checksum of a file."""
        file_obj.seek(0)
        sha256 = hashlib.sha256()
        for chunk in iter(lambda: file_obj.read(8192), b""):
            sha256.update(chunk)
        file_obj.seek(0)
        return sha256.hexdigest()

    def upload_file(
        self,
        file_obj: BinaryIO,
        storage_key: str,
        content_type: Optional[str] = None,
    ) -> dict:
        """Upload a file to S3/MinIO."""
        self._ensure_bucket_exists()
        if content_type is None:
            content_type = mimetypes.guess_type(storage_key)[0] or "application/octet-stream"

        self.s3_client.upload_fileobj(
            file_obj,
            self.bucket,
            storage_key,
            ExtraArgs={"ContentType": content_type},
        )

        return {
            "bucket": self.bucket,
            "key": storage_key,
            "region": settings.S3_REGION,
        }

    def download_file(self, storage_key: str) -> bytes:
        """Download a file from S3/MinIO."""
        self._ensure_bucket_exists()
        response = self.s3_client.get_object(Bucket=self.bucket, Key=storage_key)
        return response["Body"].read()

    def delete_file(self, storage_key: str) -> bool:
        """Delete a file from S3/MinIO."""
        self._ensure_bucket_exists()
        try:
            self.s3_client.delete_object(Bucket=self.bucket, Key=storage_key)
            return True
        except ClientError:
            return False

    def generate_presigned_url(
        self,
        storage_key: str,
        expiration: int = 3600,
        filename: Optional[str] = None,
    ) -> str:
        """Generate a presigned URL for downloading."""
        self._ensure_bucket_exists()
        params = {
            "Bucket": self.bucket,
            "Key": storage_key,
        }
        if filename:
            params["ResponseContentDisposition"] = f'attachment; filename="{filename}"'

        url = self.s3_client.generate_presigned_url(
            "get_object",
            Params=params,
            ExpiresIn=expiration,
        )

        # If public URL is configured, rewrite to use it
        if settings.S3_PUBLIC_URL:
            url = url.replace(settings.S3_ENDPOINT_URL, settings.S3_PUBLIC_URL)

        return url

    def generate_presigned_upload_url(
        self,
        storage_key: str,
        expiration: int = 3600,
        content_type: Optional[str] = None,
    ) -> dict:
        """Generate a presigned URL for direct upload."""
        self._ensure_bucket_exists()
        params = {
            "Bucket": self.bucket,
            "Key": storage_key,
        }
        if content_type:
            params["ContentType"] = content_type

        url = self.s3_client.generate_presigned_url(
            "put_object",
            Params=params,
            ExpiresIn=expiration,
        )

        return {
            "url": url,
            "fields": {},
            "method": "PUT",
        }

    def file_exists(self, storage_key: str) -> bool:
        """Check if a file exists in storage."""
        self._ensure_bucket_exists()
        try:
            self.s3_client.head_object(Bucket=self.bucket, Key=storage_key)
            return True
        except ClientError:
            return False

    def get_file_metadata(self, storage_key: str) -> Optional[dict]:
        """Get file metadata without downloading."""
        self._ensure_bucket_exists()
        try:
            response = self.s3_client.head_object(Bucket=self.bucket, Key=storage_key)
            return {
                "size": response["ContentLength"],
                "content_type": response.get("ContentType"),
                "last_modified": response["LastModified"],
                "etag": response["ETag"].strip('"'),
                "metadata": response.get("Metadata", {}),
            }
        except ClientError:
            return None

    def list_files(self, prefix: str, max_keys: int = 1000) -> list:
        """List files with a given prefix."""
        self._ensure_bucket_exists()
        response = self.s3_client.list_objects_v2(
            Bucket=self.bucket,
            Prefix=prefix,
            MaxKeys=max_keys,
        )
        return response.get("Contents", [])


# Global instance
storage_service = StorageService()