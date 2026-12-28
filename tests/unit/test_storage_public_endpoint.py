"""A presigned URL-ek a böngészőből elérhető címre mutatnak, a szerver viszont a belső címen éri el a MinIO-t."""
import pytest

from conftest import _prepare_env

_prepare_env()

from core.config import Config, config  # noqa: E402
from services.files.main import ObjectStorageClient  # noqa: E402

INTERNAL, PUBLIC = "http://worf-minio:9000", "https://files.example.com"


@pytest.fixture()
def storage_config(monkeypatch):
    monkeypatch.setattr(config, "MINIO_ENDPOINT", INTERNAL)
    monkeypatch.setattr(config, "MINIO_ACCESS_KEY", "kulcs")
    monkeypatch.setattr(config, "MINIO_SECRET_KEY", "titok")
    monkeypatch.setattr(config, "MINIO_BUCKET", "worf-files")
    return monkeypatch


def _presigned(client: ObjectStorageClient) -> list[str]:
    return [
        client.presigned_get_url("users/a/b", filename="a.txt", mime_type="text/plain"),
        client.presigned_put_url("users/a/b"),
        client.presigned_post("users/a/b")["url"],
    ]


def test_presigned_urls_use_the_public_endpoint(storage_config):
    storage_config.setattr(config, "MINIO_PUBLIC_ENDPOINT", PUBLIC)
    client = ObjectStorageClient(provider="minio")

    assert all(url.startswith(f"{PUBLIC}/worf-files") for url in _presigned(client))
    assert client._s3.meta.endpoint_url == INTERNAL


def test_without_public_endpoint_nothing_changes(storage_config):
    storage_config.setattr(config, "MINIO_PUBLIC_ENDPOINT", INTERNAL)
    assert all(url.startswith(f"{INTERNAL}/worf-files") for url in _presigned(ObjectStorageClient(provider="minio")))


@pytest.mark.parametrize("value, expected", [("", INTERNAL), ("  ", INTERNAL), (f" {PUBLIC} ", PUBLIC)])
def test_public_endpoint_defaults_to_the_internal_one(monkeypatch, value, expected):
    monkeypatch.setenv("MINIO_ENDPOINT", INTERNAL)
    monkeypatch.setenv("MINIO_PUBLIC_ENDPOINT", value)
    assert Config().MINIO_PUBLIC_ENDPOINT == expected
