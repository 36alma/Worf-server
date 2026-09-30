"""MeetingMinutesIDCorver (AES-GCM opaque id kódoló) unit tesztjei."""
import importlib
import uuid

import pytest

from conftest import _prepare_env

_prepare_env()

cover_module = importlib.import_module("services.minutes.utils.get.cover")


def test_encode_decode_round_trip():
    codec = cover_module.MeetingMinutesIDCorver()
    original = uuid.uuid4()
    encoded = codec.encode(original)
    assert isinstance(encoded, str)
    decoded = codec.decode(encoded)
    assert decoded == original


def test_decode_rejects_tampered_payload():
    codec = cover_module.MeetingMinutesIDCorver()
    encoded = codec.encode(uuid.uuid4())
    tampered = encoded[:-4] + ("A" if encoded[-4] != "A" else "B") + encoded[-3:]

    with pytest.raises(Exception) as exc_info:
        codec.decode(tampered)
    assert getattr(exc_info.value, "status_code", None) == 422


def test_decode_rejects_garbage_input():
    codec = cover_module.MeetingMinutesIDCorver()
    with pytest.raises(Exception) as exc_info:
        codec.decode("not-a-valid-token")
    assert getattr(exc_info.value, "status_code", None) == 422


def test_two_different_ids_produce_different_ciphertext():
    codec = cover_module.MeetingMinutesIDCorver()
    first = codec.encode(uuid.uuid4())
    second = codec.encode(uuid.uuid4())
    assert first != second
