"""Egy nem válaszoló tárhely nem tarthatja fel percekig a szerver indulását."""
import socket
import time

import pytest
from botocore.exceptions import ReadTimeoutError

from core import config
from services.files.main import ObjectStorageClient


def test_timeout_limits_a_storage_that_never_answers(monkeypatch):
    with socket.create_server(("127.0.0.1", 0)) as silent:  # elfogadja a kapcsolatot, de sosem válaszol
        monkeypatch.setattr(config, "STORAGE_PROVIDER", "minio")
        monkeypatch.setattr(config, "MINIO_ENDPOINT", f"http://127.0.0.1:{silent.getsockname()[1]}")
        monkeypatch.setattr(config, "MINIO_ACCESS_KEY", "x")
        monkeypatch.setattr(config, "MINIO_SECRET_KEY", "x")

        started = time.monotonic()
        with pytest.raises(ReadTimeoutError):
            ObjectStorageClient(timeout=0.3).sync_bucket_cors(["https://example.com"])
        assert time.monotonic() - started < 3


def test_default_client_keeps_the_botocore_limits():
    assert ObjectStorageClient._client(
        {"access_key": "x", "secret_key": "x"}, "http://127.0.0.1:1").meta.config.read_timeout == 60
