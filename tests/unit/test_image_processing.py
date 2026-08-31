"""ImageProcessingService (kép-feltöltés validáció + thumbnail/preview
generálás) tesztjei: érvényes kép feldolgozása, átnevezett nem-kép fájl
elutasítása, decompression-bomb elleni védelem, EXIF-eltávolítás."""
import importlib
import io

import pytest
from fastapi import HTTPException
from PIL import Image

from conftest import _prepare_env

_prepare_env()

image_service_module = importlib.import_module("services.files.image_service")
ImageProcessingService = image_service_module.ImageProcessingService

service = ImageProcessingService()


def _make_jpeg_bytes(width: int = 800, height: int = 600, with_exif: bool = False) -> bytes:
    img = Image.new("RGB", (width, height), color=(200, 50, 50))
    buf = io.BytesIO()
    if with_exif:
        exif = img.getexif()
        exif[0x0112] = 1  # Orientation
        exif[0x927C] = b"fake-maker-note"  # MakerNote - "device data"
        img.save(buf, format="JPEG", exif=exif.tobytes())
    else:
        img.save(buf, format="JPEG")
    return buf.getvalue()


def test_valid_image_generates_thumbnail_and_preview_with_expected_size():
    data = _make_jpeg_bytes(width=3200, height=1600)

    fmt, width, height = service.validate_image(data)
    assert fmt == "JPEG"
    assert (width, height) == (3200, 1600)

    thumb_bytes, preview_bytes = service.generate_derivatives(data)

    thumb = Image.open(io.BytesIO(thumb_bytes))
    assert thumb.format == "WEBP"
    assert max(thumb.size) <= 300

    preview = Image.open(io.BytesIO(preview_bytes))
    assert preview.format == "WEBP"
    assert preview.width == 1600
    assert preview.height == 800  # aránytartás: 3200x1600 -> 1600x800


def test_small_image_preview_keeps_original_size():
    data = _make_jpeg_bytes(width=400, height=300)

    _, preview_bytes = service.generate_derivatives(data)
    preview = Image.open(io.BytesIO(preview_bytes))
    assert preview.size == (400, 300)


def test_renamed_non_image_file_is_rejected():
    """.txt tartalom .jpg-nek 'álcázva' - a Pillow-alapú validáció (nem a
    kiterjesztés) buktatja meg."""
    fake_image = b"this is definitely not an image, just plain text content"

    with pytest.raises(HTTPException) as exc:
        service.validate_image(fake_image)
    assert exc.value.status_code == 422


def test_decompression_bomb_is_rejected_without_hanging(monkeypatch):
    monkeypatch.setattr(image_service_module, "MAX_IMAGE_PIXELS", 100)
    # Pillow saját (2x-es küszöbű) védelme ne akadjon el a teszt-limiten -
    # monkeypatch, hogy a teszt után automatikusan visszaálljon.
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", None)

    # 50x50 = 2500 pixel > 100 (a tesztre lecsökkentett limit)
    data = _make_jpeg_bytes(width=50, height=50)

    with pytest.raises(HTTPException) as exc:
        service.validate_image(data)
    assert exc.value.status_code == 422


def test_exif_is_stripped_from_derivatives():
    data = _make_jpeg_bytes(width=200, height=200, with_exif=True)

    original = Image.open(io.BytesIO(data))
    assert len(original.getexif()) > 0  # a bemenet ténylegesen tartalmaz EXIF-et

    thumb_bytes, preview_bytes = service.generate_derivatives(data)

    thumb = Image.open(io.BytesIO(thumb_bytes))
    preview = Image.open(io.BytesIO(preview_bytes))
    assert len(thumb.getexif()) == 0
    assert len(preview.getexif()) == 0
    assert "exif" not in thumb.info
    assert "exif" not in preview.info


def test_unsupported_format_is_rejected():
    img = Image.new("RGB", (100, 100), color="blue")
    buf = io.BytesIO()
    img.save(buf, format="BMP")

    with pytest.raises(HTTPException) as exc:
        service.validate_image(buf.getvalue())
    assert exc.value.status_code == 422
