"""FolderID (mappaazonosito AES-GCM kodolo) unit tesztjei."""
import importlib
import uuid

import pytest
from fastapi import HTTPException

from conftest import _prepare_env

_prepare_env()

folders_id_module = importlib.import_module("services.files.utils.get.folders_id")


def test_encode_decode_round_trip():
    codec = folders_id_module.FolderID()
    original = uuid.uuid4()

    encoded = codec.encode(original)
    decoded = codec.decode(encoded)

    assert decoded == original


def test_encode_is_not_deterministic():
    """Kulonbozo nonce -> kulonbozo ciphertext ugyanarra a UUID-re."""
    codec = folders_id_module.FolderID()
    original = uuid.uuid4()

    assert codec.encode(original) != codec.encode(original)


def test_decode_rejects_garbage_input():
    codec = folders_id_module.FolderID()
    with pytest.raises(HTTPException) as exc:
        codec.decode("not-valid-base64!!")
    assert exc.value.status_code == 422


def test_decode_rejects_tampered_ciphertext():
    codec = folders_id_module.FolderID()
    encoded = codec.encode(uuid.uuid4())

    tampered = encoded[:-4] + ("A" if encoded[-4] != "A" else "B") + encoded[-3:]
    with pytest.raises(HTTPException) as exc:
        codec.decode(tampered)
    assert exc.value.status_code == 422


def test_decode_rejects_too_short_payload():
    codec = folders_id_module.FolderID()
    with pytest.raises(HTTPException) as exc:
        codec.decode("AAAA")
    assert exc.value.status_code == 422
