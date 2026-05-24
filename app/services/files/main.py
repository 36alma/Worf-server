import os
from datetime import timedelta
from typing import Any, BinaryIO, TypedDict

import boto3
from fastapi import HTTPException
from botocore.exceptions import ClientError
from mypy_boto3_s3.client import S3Client

from core import config

# SECURITY FIX: VULN-009
# MinIO policy requirement: use a scoped service account limited to
# s3:GetObject, s3:PutObject, s3:DeleteObject and s3:ListBucket only for
# the configured bucket and the application-owned users/* and groups/* prefixes.
MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024
ALLOWED_MIME_TYPES = {
    "application/pdf",
    "image/jpeg",
    "image/png",
    "image/webp",
    "text/plain",
    "application/octet-stream",
}

try:
    import magic
except ImportError:  # pragma: no cover - optional dependency fallback
    magic = None


class ObjectInfo(TypedDict):
    key: str
    size: int
    last_modified: Any


class ObjectMetadata(TypedDict):
    size: int
    content_type: str | None
    last_modified: Any
    etag: str
    metadata: dict[str, str]


class MinIOClient:

    def __init__(
        self
    ):
        self._s3: S3Client =boto3.client(
                "s3",
                endpoint_url=config.MINIO_ENDPOINT,
                aws_access_key_id=config.MINIO_ACCESS_KEY,  # SECURITY FIX: VULN-009
                aws_secret_access_key=config.MINIO_SECRET_KEY,  # SECURITY FIX: VULN-009
            )

    # ──────────────────────────────────────────────
    # BUCKET KEZELÉS
    # ──────────────────────────────────────────────

    def bucket_exists(self, bucket: str = config.MINIO_BUCKET) -> bool:
        """Visszaadja, hogy létezik-e a bucket."""
        try:
            self._s3.head_bucket(Bucket=bucket)
            return True
        except ClientError:
            return False

    # ──────────────────────────────────────────────
    # OBJEKTUM LISTÁZÁS
    # ──────────────────────────────────────────────

    def list_objects(self, bucket: str = config.MINIO_BUCKET, prefix: str = "") -> list[ObjectInfo]:
        """
        Listázza a bucket objektumait.
        Minden elem: {"key": str, "size": int, "last_modified": datetime}
        """
        paginator = self._s3.get_paginator("list_objects_v2")
        result: list[ObjectInfo] = []
        for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
            for obj in page.get("Contents", []):
                key = obj.get("Key")
                size = obj.get("Size")
                last_modified = obj.get("LastModified")
                if key is None or size is None or last_modified is None:
                    continue
                result.append({
                    "key": key,
                    "size": size,
                    "last_modified": last_modified,
                })
        return result

    # ──────────────────────────────────────────────
    # UPLOAD
    # ──────────────────────────────────────────────

    def _assert_object_ownership(self, object_key: str, user_id: str, group_id: str | None = None) -> None:
        """
        Enforce that object_key starts with the correct prefix:
        - User files:  users/{user_id}/
        - Group files: groups/{group_id}/
        Raise HTTP 403 if the key does not match.
        """
        if group_id:
            allowed_prefix = f"groups/{group_id}/"
        else:
            allowed_prefix = f"users/{user_id}/"
        if not object_key.startswith(allowed_prefix):
            raise HTTPException(status_code=403, detail="Hozzáférés megtagadva.")  # SECURITY FIX: VULN-009

    def _assert_upload_constraints(
        self,
        data: bytes | None = None,
        content_type: str | None = None,
        content_length: int | None = None,
    ) -> None:
        size = content_length if content_length is not None else len(data or b"")
        if size > MAX_FILE_SIZE_BYTES:
            raise HTTPException(status_code=413, detail="A fájl túl nagy.")  # SECURITY FIX: VULN-009
        detected_type = content_type
        if data and magic is not None:
            detected_type = magic.from_buffer(data[:4096], mime=True)
        if detected_type and detected_type not in ALLOWED_MIME_TYPES:
            raise HTTPException(status_code=415, detail="Nem támogatott fájltípus.")  # SECURITY FIX: VULN-009

    def upload_file(
        self,
        object_key: str,
        file_path: str,
        content_type: str | None = None,
        bucket: str = config.MINIO_BUCKET,
        metadata: dict[str, str] | None = None,
        user_id: str | None = None,
        group_id: str | None = None,
    ) -> None:
        """Feltölt egy fájlt a lemezről."""
        if user_id is None:
            raise HTTPException(status_code=403, detail="Hozzáférés megtagadva.")  # SECURITY FIX: VULN-009
        self._assert_object_ownership(object_key=object_key, user_id=user_id, group_id=group_id)
        file_size = os.path.getsize(file_path)
        with open(file_path, "rb") as uploaded_file:
            sample = uploaded_file.read(4096)
        self._assert_upload_constraints(data=sample, content_type=content_type, content_length=file_size)
        extra: dict[str, Any] = {}
        if content_type:
            extra["ContentType"] = content_type
        if metadata:
            extra["Metadata"] = metadata
        self._s3.upload_file(
            Filename=file_path,
            Bucket=bucket,
            Key=object_key,
            ExtraArgs=extra or None,
        )

    def upload_fileobj(
        self,
        object_key: str,
        fileobj: BinaryIO,
        content_type: str | None = None,
        bucket: str = config.MINIO_BUCKET,
        metadata: dict[str, str] | None = None,
        user_id: str | None = None,
        group_id: str | None = None,
        content_length: int | None = None,
    ) -> None:
        """Feltölt egy már megnyitott file-like objektumot (pl. BytesIO)."""
        if user_id is None:
            raise HTTPException(status_code=403, detail="Hozzáférés megtagadva.")  # SECURITY FIX: VULN-009
        self._assert_object_ownership(object_key=object_key, user_id=user_id, group_id=group_id)
        self._assert_upload_constraints(content_type=content_type, content_length=content_length)
        extra: dict[str, Any] = {}
        if content_type:
            extra["ContentType"] = content_type
        if metadata:
            extra["Metadata"] = metadata
        self._s3.upload_fileobj(
            Fileobj=fileobj,
            Bucket=bucket,
            Key=object_key,
            ExtraArgs=extra or None,
        )

    def upload_bytes(
        self,
        object_key: str,
        data: bytes,
        bucket: str = config.MINIO_BUCKET,
        content_type: str = "application/octet-stream",
        user_id: str | None = None,
        group_id: str | None = None,
    ) -> None:
        """Feltölt nyers bytes adatot."""
        import io
        self._assert_upload_constraints(data=data, content_type=content_type, content_length=len(data))  # SECURITY FIX: VULN-009
        self.upload_fileobj(object_key, io.BytesIO(data), content_type, bucket, user_id=user_id, group_id=group_id, content_length=len(data))

    # ──────────────────────────────────────────────
    # DOWNLOAD
    # ──────────────────────────────────────────────

    def download_file(self, object_key: str, dest_path: str, bucket: str = config.MINIO_BUCKET) -> None:
        """Letölti az objektumot fájlba."""
        os.makedirs(os.path.dirname(dest_path) or ".", exist_ok=True)
        self._s3.download_file(Bucket=bucket, Key=object_key, Filename=dest_path)

    def download_bytes(self, object_key: str, bucket: str = config.MINIO_BUCKET) -> bytes:
        """Letölti az objektumot memóriába, bytes-ként adja vissza."""
        import io
        buf = io.BytesIO()
        self._s3.download_fileobj(Bucket=bucket, Key=object_key, Fileobj=buf)
        return buf.getvalue()

    def download_text(
        self, object_key: str, bucket: str = config.MINIO_BUCKET, encoding: str = "utf-8"
    ) -> str:
        """Letölti az objektumot és dekódolja szöveggé."""
        return self.download_bytes(object_key, bucket).decode(encoding)

    # ──────────────────────────────────────────────
    # TÖRLÉS
    # ──────────────────────────────────────────────

    def delete_object(self, object_key: str, bucket: str = config.MINIO_BUCKET, user_id: str | None = None, group_id: str | None = None) -> None:
        """Töröl egy objektumot."""
        if user_id is None:
            raise HTTPException(status_code=403, detail="Hozzáférés megtagadva.")  # SECURITY FIX: VULN-009
        self._assert_object_ownership(object_key=object_key, user_id=user_id, group_id=group_id)
        self._s3.delete_object(Bucket=bucket, Key=object_key)

    def delete_objects(self, keys: list[str], bucket: str = config.MINIO_BUCKET, user_id: str | None = None, group_id: str | None = None) -> list[str]:
        """
        Töröl több objektumot egyszerre (max 1000/kérés).
        Visszaadja a hibásan törölt kulcsok listáját.
        """
        errors: list[str] = []
        if user_id is None:
            raise HTTPException(status_code=403, detail="Hozzáférés megtagadva.")  # SECURITY FIX: VULN-009
        for key in keys:
            self._assert_object_ownership(object_key=key, user_id=user_id, group_id=group_id)
        # boto3 max 1000 kulcsot fogad egyszerre
        for i in range(0, len(keys), 1000):
            chunk = keys[i:i + 1000]
            resp = self._s3.delete_objects(
                Bucket=bucket,
                Delete={"Objects": [{"Key": k} for k in chunk]},
            )
            errors.extend(key for e in resp.get("Errors", []) if (key := e.get("Key")) is not None)
        return errors

    # ──────────────────────────────────────────────
    # COPY / MOVE
    # ──────────────────────────────────────────────

    def copy_object(
        self,
        src_bucket: str,
        src_key: str,
        dst_bucket: str,
        dst_key: str,
    ) -> None:
        """Másol egy objektumot (akár másik bucketbe)."""
        raise HTTPException(status_code=403, detail="Admin object copy is disabled in application code.")  # SECURITY FIX: VULN-009

    def move_object(
        self,
        src_bucket: str,
        src_key: str,
        dst_bucket: str,
        dst_key: str,
    ) -> None:
        """Áthelyez egy objektumot (copy + delete)."""
        raise HTTPException(status_code=403, detail="Admin object move is disabled in application code.")  # SECURITY FIX: VULN-009

    # ──────────────────────────────────────────────
    # OBJEKTUM INFO
    # ──────────────────────────────────────────────

    def object_exists(self, object_key: str, bucket: str = config.MINIO_BUCKET) -> bool:
        """Megvizsgálja, hogy létezik-e az objektum."""
        try:
            self._s3.head_object(Bucket=bucket, Key=object_key)
            return True
        except ClientError:
            return False

    def get_object_metadata(self, object_key: str, bucket: str = config.MINIO_BUCKET) -> ObjectMetadata:
        """Visszaadja az objektum metaadatait (méret, content-type, stb.)."""
        resp = self._s3.head_object(Bucket=bucket, Key=object_key)
        return {
            "size": resp["ContentLength"],
            "content_type": resp.get("ContentType"),
            "last_modified": resp["LastModified"],
            "etag": resp["ETag"].strip('"'),
            "metadata": resp.get("Metadata", {}),
        }

    # ──────────────────────────────────────────────
    # PRESIGNED URL-ek
    # ──────────────────────────────────────────────

    def presigned_get_url(
        self,
        object_key: str,
        bucket: str = config.MINIO_BUCKET,
        expires_in: timedelta = timedelta(hours=1),
        user_id: str | None = None,
        group_id: str | None = None,
    ) -> str:
        """
        Generál egy presigned GET URL-t (letöltés/megtekintés).
        expires_in: timedelta (alapértelmezett: 1 óra)
        """
        if user_id is None:
            raise HTTPException(status_code=403, detail="Hozzáférés megtagadva.")  # SECURITY FIX: VULN-009
        self._assert_object_ownership(object_key=object_key, user_id=user_id, group_id=group_id)
        return self._s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": object_key},
            ExpiresIn=int(expires_in.total_seconds()),
        )

    def presigned_put_url(
        self,
        object_key: str,
        bucket: str = config.MINIO_BUCKET,
        expires_in: timedelta = timedelta(hours=1),
        content_type: str | None = None,
        user_id: str | None = None,
        group_id: str | None = None,
    ) -> str:
        """
        Generál egy presigned PUT URL-t (közvetlen feltöltés a kliensről).
        """
        if user_id is None:
            raise HTTPException(status_code=403, detail="Hozzáférés megtagadva.")  # SECURITY FIX: VULN-009
        self._assert_object_ownership(object_key=object_key, user_id=user_id, group_id=group_id)
        self._assert_upload_constraints(content_type=content_type)
        params: dict[str, str] = {"Bucket": bucket, "Key": object_key}
        if content_type:
            params["ContentType"] = content_type
        return self._s3.generate_presigned_url(
            "put_object",
            Params=params,
            ExpiresIn=int(expires_in.total_seconds()),
        )

    def presigned_post(
        self,
        object_key: str,
        bucket: str = config.MINIO_BUCKET,
        expires_in: timedelta = timedelta(hours=1),
        max_size_bytes: int | None = None,
        user_id: str | None = None,
        group_id: str | None = None,
    ) -> dict[str, Any]:
        """
        Generál presigned POST adatokat (form-based feltöltés).
        Visszaadja: {"url": str, "fields": dict}
        """
        if user_id is None:
            raise HTTPException(status_code=403, detail="Hozzáférés megtagadva.")  # SECURITY FIX: VULN-009
        self._assert_object_ownership(object_key=object_key, user_id=user_id, group_id=group_id)
        conditions: list[Any] = []
        effective_max_size = min(max_size_bytes or MAX_FILE_SIZE_BYTES, MAX_FILE_SIZE_BYTES)
        conditions.append(["content-length-range", 0, effective_max_size])  # SECURITY FIX: VULN-009

        return self._s3.generate_presigned_post(
            Bucket=bucket,
            Key=object_key,
            ExpiresIn=int(expires_in.total_seconds()),
            Conditions=conditions or None,
        )
