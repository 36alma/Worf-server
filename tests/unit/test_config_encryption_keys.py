"""A doménenkénti titkosítási kulcsok ellenőrzése induláskor: üres vagy hibás hosszúságú kulccsal nincs indulás."""
import pytest
from fastapi import HTTPException

from conftest import _prepare_env

_prepare_env()

from core import errorhandel  # noqa: E402
from core.config import Config  # noqa: E402

KEY_NAMES = [
    "GROUP_KEY", "USER_KEY", "ROLE_KEY", "TOTP_KEY", "TASK_KEY", "TASK_HISTORY_KEY", "FILESIDKEY", "FOLDERIDKEY",
    "POST_CATEGORY_KEY", "POST_KEY", "MEETING_MINUTES_KEY", "NOTIFICATION_KEY", "NOTIFICATION_DATA_KEY",
]


@pytest.fixture()
def warnings(monkeypatch):
    """Összegyűjti a hibaosztályok által naplózott üzeneteket."""
    messages: list[str] = []
    monkeypatch.setattr(errorhandel.logger, "warning", lambda **kwargs: messages.append(kwargs["msg"]))
    return messages


def test_config_starts_with_32_byte_keys():
    assert len(Config().USER_KEY) == 32


@pytest.mark.parametrize("name", KEY_NAMES)
@pytest.mark.parametrize("value", ["", "ab" * 16, "ab" * 31, "ab" * 33])
def test_config_refuses_empty_or_wrong_length_key(monkeypatch, warnings, name, value):
    monkeypatch.setenv(name, value)

    with pytest.raises(HTTPException):
        Config()

    assert len(warnings) == 1
    assert f"kulcs: {name}." in warnings[0]
    assert not value or value not in warnings[0]


def test_config_refuses_unset_key(monkeypatch, warnings):
    monkeypatch.delenv("USER_KEY")

    with pytest.raises(HTTPException):
        Config()

    assert "kulcs: USER_KEY." in warnings[0]


def test_every_invalid_key_is_named_at_once(monkeypatch, warnings):
    monkeypatch.setenv("USER_KEY", "")
    monkeypatch.setenv("TOTP_KEY", "ab")

    with pytest.raises(HTTPException):
        Config()

    assert "USER_KEY, TOTP_KEY" in warnings[0]
