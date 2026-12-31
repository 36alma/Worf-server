"""A derivált-generálás a tárolt objektumot dekódolás előtt újra ellenőrzi."""
import io
import uuid

import pytest
from fastapi import HTTPException
from PIL import Image

from conftest import _prepare_env

_prepare_env()

from core import logger as logger_singleton  # noqa: E402
from services.files import image_service as image_module  # noqa: E402


class _FakeStorage:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.uploaded: list[str] = []

    def download_bytes(self, key):
        return self.data

    def upload_bytes(self, key, data, content_type):
        self.uploaded.append(key)


@pytest.fixture(autouse=True)
def _silence_logs(monkeypatch):
    for level in ("error", "info"):
        monkeypatch.setattr(logger_singleton, level, lambda *a, **k: None)


def _image(fmt: str, size: tuple[int, int] = (20, 20)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size).save(buf, format=fmt)
    return buf.getvalue()


def _process(storage: _FakeStorage):
    return image_module.ImageProcessingService().process_upload(storage, "key", uuid.uuid4())


def test_allowed_image_is_processed():
    storage = _FakeStorage(_image("PNG"))

    _process(storage)

    assert len(storage.uploaded) == 2


@pytest.mark.parametrize("data", [_image("BMP"), _image("TIFF"), b"not an image"])
def test_swapped_content_is_rejected(data):
    storage = _FakeStorage(data)

    with pytest.raises(HTTPException):
        _process(storage)

    assert storage.uploaded == []


def test_pixel_limit_applies(monkeypatch):
    monkeypatch.setattr(image_module, "MAX_IMAGE_PIXELS", 100)
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", Image.MAX_IMAGE_PIXELS)
    storage = _FakeStorage(_image("PNG"))

    with pytest.raises(HTTPException):
        _process(storage)

    assert storage.uploaded == []
