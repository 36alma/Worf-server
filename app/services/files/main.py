import os
import re
import unicodedata
from datetime import timedelta
from typing import TYPE_CHECKING, Any, BinaryIO, TypedDict
from urllib.parse import quote
from uuid import UUID

import boto3
from fastapi import HTTPException
from botocore.config import Config
from botocore.exceptions import ClientError

from core import config

if TYPE_CHECKING:
    from mypy_boto3_s3.client import S3Client


MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024
# SECURITY FIX: Removed 'application/octet-stream' which bypasses MIME restrictions
ALLOWED_MIME_TYPES = {
    "application/pdf",
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/gif",
    "text/plain",
    "text/csv",
    "application/json",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",      # .xlsx
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",  # .docx
}

try:
    import magic  # pyright: ignore[reportMissingImports]
except ImportError:
    magic = None  # pyright: ignore[reportVariableType]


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


def _provider_config(provider: str | None = None) -> dict[str, str]:
    p = (provider or config.STORAGE_PROVIDER).lower()
    if p == "s3":
        return {
            "access_key": config.S3_ACCESS_KEY,
            "secret_key": config.S3_SECRET_KEY,
            "endpoint": config.S3_ENDPOINT,
            "bucket": config.S3_BUCKET,
        }
    if p == "r2":
        return {
            "access_key": config.R2_ACCESS_KEY,
            "secret_key": config.R2_SECRET_KEY,
            "endpoint": config.R2_ENDPOINT,
            "bucket": config.R2_BUCKET,
        }
    return {
        "access_key": config.MINIO_ACCESS_KEY,
        "secret_key": config.MINIO_SECRET_KEY,
        "endpoint": config.MINIO_ENDPOINT,
        "public_endpoint": config.MINIO_PUBLIC_ENDPOINT,
        "bucket": config.MINIO_BUCKET,
    }


def _content_disposition(disposition: str, filename: str) -> str:
    """RFC 6266 fejléc: ASCII tartaléknév, plusz UTF-8 `filename*` az ékezetes nevekhez.

    Az `ő` és `ű` a fejlécben nyersen nem küldhető (nem ISO-8859-1 karakter).
    """
    ascii_name = unicodedata.normalize("NFKD", filename).encode("ascii", "ignore").decode()
    fallback = re.sub(r"[^a-zA-Z0-9._\- ()]", "_", ascii_name) or "file"
    return f"{disposition}; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename, safe='')}"


class ObjectStorageClient:

    def __init__(self, provider: str | None = None, timeout: float | None = None):
        """A `timeout` (mp) megadásakor nincs újrapróbálkozás sem: induláskor egy nem válaszoló tárhely az
        alapértelmezett 60 mp-es korláttal és ismétlésekkel percekig feltartaná a szervert."""
        cfg = _provider_config(provider)
        self._provider = (provider or config.STORAGE_PROVIDER).lower()
        self._default_bucket = cfg["bucket"]
        self._s3 = self._client(cfg, cfg["endpoint"], timeout)
        # A presigned URL-t a böngésző nyitja meg, és az aláírás a hosztnévre is szól, ezért ezeket a kívülről
        # elérhető címre kell aláírni, nem a belsőre (pl. a Docker-hálózat `worf-minio` nevére).
        public_endpoint = cfg.get("public_endpoint", cfg["endpoint"])
        self._presign = self._s3 if public_endpoint == cfg["endpoint"] else self._client(cfg, public_endpoint, timeout)

    @staticmethod
    def _client(cfg: dict[str, str], endpoint: str, timeout: float | None = None) -> "S3Client":
        limits = Config() if timeout is None else Config(
            connect_timeout=timeout, read_timeout=timeout, retries={"total_max_attempts": 1})
        return boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=cfg["access_key"],
            aws_secret_access_key=cfg["secret_key"],
            # MinIO és R2 nem támogatja az újabb botocore alapértelmezett
            # flexible checksum fejléceit (pl. x-amz-sdk-checksum-algorithm),
            # emiatt NotImplemented hibát adnak vissza CORS-szinkron közben.
            config=Config(
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
            ).merge(limits),
        )

    @property
    def default_bucket(self) -> str:
        return self._default_bucket

    @staticmethod
    def build_object_key(
        scope: str,
        owner_id: UUID,
        file_id: UUID,
        group_id: UUID | None = None,
    ) -> str:
        if scope == "group" and group_id is not None:
            return f"groups/{group_id}/{file_id}"
        return f"users/{owner_id}/{file_id}"

    # ──────────────────────────────────────────────
    # BUCKET
    # ──────────────────────────────────────────────

    def bucket_exists(self, bucket: str | None = None) -> bool:
        try:
            self._s3.head_bucket(Bucket=bucket or self._default_bucket)
            return True
        except ClientError:
            return False

    def ensure_bucket(self, bucket: str | None = None) -> None:
        """Létrehozza a bucket-et, ha még nem létezik (pl. friss MinIO/S3/R2 telepítésnél)."""
        target = bucket or self._default_bucket
        if self.bucket_exists(target):
            return
        try:
            self._s3.create_bucket(Bucket=target)
        except ClientError as e:
            code = e.response.get("Error", {}).get("Code", "")
            if code not in ("BucketAlreadyOwnedByYou", "BucketAlreadyExists"):
                raise

    def sync_bucket_cors(self, allowed_origins: list[str], bucket: str | None = None) -> None:
        """A bucket CORS szabályát szinkronizálja az API CORS middleware-ével azonos
        origin-listára, hogy a böngésző közvetlenül POST-olhasson a presigned URL-re."""
        if not allowed_origins:
            return
        self.ensure_bucket(bucket)
        self._s3.put_bucket_cors(
            Bucket=bucket or self._default_bucket,
            CORSConfiguration={
                "CORSRules": [{
                    "AllowedOrigins": allowed_origins,
                    "AllowedMethods": ["POST", "GET", "PUT"],
                    "AllowedHeaders": ["*"],
                    "ExposeHeaders": ["ETag"],
                    "MaxAgeSeconds": 3600,
                }]
            },
        )

    # ──────────────────────────────────────────────
    # LIST
    # ──────────────────────────────────────────────

    def list_objects(self, bucket: str | None = None, prefix: str = "") -> list[ObjectInfo]:
        paginator = self._s3.get_paginator("list_objects_v2")
        result: list[ObjectInfo] = []
        for page in paginator.paginate(Bucket=bucket or self._default_bucket, Prefix=prefix):
            for obj in page.get("Contents", []):
                key = obj.get("Key")
                size = obj.get("Size")
                last_modified = obj.get("LastModified")
                if key is None or size is None or last_modified is None:
                    continue
                result.append({"key": key, "size": size, "last_modified": last_modified})
        return result

    # ──────────────────────────────────────────────
    # UPLOAD (server-side)
    # ──────────────────────────────────────────────

    def _assert_upload_constraints(
        self,
        data: bytes | None = None,
        content_type: str | None = None,
        content_length: int | None = None,
    ) -> None:
        size = content_length if content_length is not None else len(data or b"")
        if size > MAX_FILE_SIZE_BYTES:
            raise HTTPException(status_code=413, detail="A fájl túl nagy.")
        detected_type = content_type
        if data and magic is not None:
            # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
            detected_type = magic.from_buffer(data[:4096], mime=True)
        if detected_type and detected_type not in ALLOWED_MIME_TYPES:
            raise HTTPException(status_code=415, detail="Nem támogatott fájltípus.")

    def upload_file(
        self,
        object_key: str,
        file_path: str,
        content_type: str | None = None,
        bucket: str | None = None,
        metadata: dict[str, str] | None = None,
    ) -> None:
        file_size = os.path.getsize(file_path)
        with open(file_path, "rb") as uploaded_file:
            sample = uploaded_file.read(4096)
        self._assert_upload_constraints(
            data=sample,
            content_type=content_type,
            content_length=file_size)
        extra: dict[str, Any] = {}
        if content_type:
            extra["ContentType"] = content_type
        if metadata:
            extra["Metadata"] = metadata
        self._s3.upload_file(
            Filename=file_path,
            Bucket=bucket or self._default_bucket,
            Key=object_key,
            ExtraArgs=extra or None,
        )

    def upload_fileobj(
        self,
        object_key: str,
        fileobj: BinaryIO,
        content_type: str | None = None,
        bucket: str | None = None,
        metadata: dict[str, str] | None = None,
        content_length: int | None = None,
    ) -> None:
        self._assert_upload_constraints(content_type=content_type, content_length=content_length)
        extra: dict[str, Any] = {}
        if content_type:
            extra["ContentType"] = content_type
        if metadata:
            extra["Metadata"] = metadata
        self._s3.upload_fileobj(
            Fileobj=fileobj,
            Bucket=bucket or self._default_bucket,
            Key=object_key,
            ExtraArgs=extra or None,
        )

    def upload_bytes(
        self,
        object_key: str,
        data: bytes,
        bucket: str | None = None,
        content_type: str = "application/octet-stream",
    ) -> None:
        import io
        self._assert_upload_constraints(
            data=data,
            content_type=content_type,
            content_length=len(data))
        self.upload_fileobj(
            object_key,
            io.BytesIO(data),
            content_type,
            bucket,
            content_length=len(data))

    # ──────────────────────────────────────────────
    # DOWNLOAD
    # ──────────────────────────────────────────────

    def download_file(self, object_key: str, dest_path: str, bucket: str | None = None) -> None:
        os.makedirs(os.path.dirname(dest_path) or ".", exist_ok=True)
        self._s3.download_file(
            Bucket=bucket or self._default_bucket,
            Key=object_key,
            Filename=dest_path)

    def download_bytes(self, object_key: str, bucket: str | None = None) -> bytes:
        import io
        buf = io.BytesIO()
        self._s3.download_fileobj(
            Bucket=bucket or self._default_bucket,
            Key=object_key,
            Fileobj=buf)
        return buf.getvalue()

    def download_text(self, object_key: str, bucket: str | None = None,
                      encoding: str = "utf-8") -> str:
        return self.download_bytes(object_key, bucket).decode(encoding)

    # ──────────────────────────────────────────────
    # DELETE
    # ──────────────────────────────────────────────

    def delete_object(self, object_key: str, bucket: str | None = None) -> None:
        self._s3.delete_object(Bucket=bucket or self._default_bucket, Key=object_key)

    def delete_objects(self, keys: list[str], bucket: str | None = None) -> list[str]:
        errors: list[str] = []
        for i in range(0, len(keys), 1000):
            chunk = keys[i:i + 1000]
            resp = self._s3.delete_objects(
                Bucket=bucket or self._default_bucket,
                Delete={"Objects": [{"Key": k} for k in chunk]},
            )
            errors.extend(key for e in resp.get("Errors", []) if (key := e.get("Key")) is not None)
        return errors

    # ──────────────────────────────────────────────
    # COPY / MOVE
    # ──────────────────────────────────────────────

    def copy_object(self, src_bucket: str, src_key: str, dst_bucket: str, dst_key: str) -> None:
        raise HTTPException(
            status_code=403,
            detail="Admin object copy is disabled in application code.")

    def move_object(self, src_bucket: str, src_key: str, dst_bucket: str, dst_key: str) -> None:
        raise HTTPException(
            status_code=403,
            detail="Admin object move is disabled in application code.")

    # ──────────────────────────────────────────────
    # OBJECT INFO
    # ──────────────────────────────────────────────

    def object_exists(self, object_key: str, bucket: str | None = None) -> bool:
        try:
            self._s3.head_object(Bucket=bucket or self._default_bucket, Key=object_key)
            return True
        except ClientError:
            return False

    def get_object_head_bytes(
        self, object_key: str, num_bytes: int = 4096, bucket: str | None = None
    ) -> bytes:
        """Az objektum első néhány bájtjának letöltése (Range) tartalom-sniffeléshez.

        Nem tölti le a teljes fájlt, csak a fejrészt, így nagy fájloknál is olcsó.
        """
        resp = self._s3.get_object(
            Bucket=bucket or self._default_bucket,
            Key=object_key,
            Range=f"bytes=0-{num_bytes - 1}",
        )
        return resp["Body"].read()

    def get_object_metadata(self, object_key: str, bucket: str | None = None) -> ObjectMetadata:
        resp = self._s3.head_object(Bucket=bucket or self._default_bucket, Key=object_key)
        return {
            "size": resp["ContentLength"],
            "content_type": resp.get("ContentType"),
            "last_modified": resp["LastModified"],
            "etag": resp["ETag"].strip('"'),
            "metadata": resp.get("Metadata", {}),
        }

    # ──────────────────────────────────────────────
    # PRESIGNED URL
    # ──────────────────────────────────────────────

    def presigned_get_url(
        self,
        object_key: str,
        filename:str,
        mime_type:str,
        bucket: str | None = None,
        expires_in: timedelta = timedelta(hours=1),
        force_attachment: bool = True,
    ) -> str:
        params: dict[str, str] = {
            "Bucket": bucket or self._default_bucket,
            "Key": object_key,
            "ResponseContentDisposition": _content_disposition("inline", filename),
            "ResponseContentType": mime_type
            }
        # SECURITY: letöltésre kényszerítjük a böngészőt, hogy semmilyen tartalom
        # (pl. HTML/SVG) ne nyíljon meg inline a mi origin-ünkön.
        if force_attachment:
            params["ResponseContentDisposition"] = _content_disposition("attachment", filename)
        return self._presign.generate_presigned_url(
            "get_object",
            Params=params,
            ExpiresIn=int(expires_in.total_seconds()),
        )

    def presigned_put_url(
        self,
        object_key: str,
        bucket: str | None = None,
        expires_in: timedelta = timedelta(hours=1),
        content_type: str | None = None,
    ) -> str:
        params: dict[str, str] = {"Bucket": bucket or self._default_bucket, "Key": object_key}
        if content_type:
            params["ContentType"] = content_type
        return self._presign.generate_presigned_url(
            "put_object",
            Params=params,
            ExpiresIn=int(expires_in.total_seconds()),
        )

    def presigned_post(
        self,
        object_key: str,
        bucket: str | None = None,
        expires_in: timedelta = timedelta(hours=1),
        max_size_bytes: int | None = None,
    ) -> dict[str, Any]:
        conditions: list[Any] = []
        effective_max_size = min(max_size_bytes or MAX_FILE_SIZE_BYTES, MAX_FILE_SIZE_BYTES)
        conditions.append(["content-length-range", 0, effective_max_size])
        return self._presign.generate_presigned_post(
            Bucket=bucket or self._default_bucket,
            Key=object_key,
            ExpiresIn=int(expires_in.total_seconds()),
            Conditions=conditions or None,
        )


MinIOClient = ObjectStorageClient
