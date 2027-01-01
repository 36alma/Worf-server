import importlib
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

anyio_mode = "auto"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP_DIR = PROJECT_ROOT / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))


def _prepare_env() -> None:
    os.environ.setdefault("ENV", "dev")
    os.environ.setdefault("DB_TYPE", "postgresql")
    os.environ.setdefault("DB_HOST", "localhost")
    os.environ.setdefault("DB_PORT", "5432")
    os.environ.setdefault("DB_USER", "ci_user")
    os.environ.setdefault("DB_NAME", "ci_db")
    os.environ.setdefault("DB_PASS", "ci_not_default_secret")
    os.environ.setdefault("AUTH_JWT_SECRET", "ci_jwt_secret_please_change")
    os.environ.setdefault("AUTH_JWT_ALGORITHM", "HS256")
    os.environ.setdefault("SUPPORT_MAIL", "ci@example.com")
    os.environ.setdefault("DATA_ENCRYPTION_KEY", "ci_data_encryption_key_32_chars")
    os.environ.setdefault(
        "DATA_ENCRYPTION_SALT",
        "8f6f06c3d8b71ee81fdbce52ae94f9f4f49a2e849633b7f1ca0d793c7ee76cc9",
    )
    os.environ.setdefault("EXPO_ECHANCED_SECURITY_MODE", "True")
    os.environ.setdefault("EXPO_ACCESS_TOKEN", "ci_expo_token")
    os.environ.setdefault("REDIS_HOST", "127.0.0.1")
    os.environ.setdefault("REDIS_PORT", "6379")
    os.environ.setdefault("Domain", "localhost")
    os.environ.setdefault("MAIL", "False")
    os.environ.setdefault("TELEGRAM", "False")
    os.environ.setdefault("LOAD_DEFAULT_CONFIG", "True")
    # Encryption keys for tests (32 bytes = 256 bits for AES-256-GCM)
    test_key_hex = "0" * 64  # 32 bytes in hex
    os.environ.setdefault("GROUP_KEY", test_key_hex)
    os.environ.setdefault("USER_KEY", test_key_hex)
    os.environ.setdefault("ROLE_KEY", test_key_hex)
    os.environ.setdefault("TOTP_KEY", test_key_hex)
    os.environ.setdefault("TASK_KEY", test_key_hex)
    os.environ.setdefault("FILESIDKEY", test_key_hex)
    os.environ.setdefault("FOLDERIDKEY", test_key_hex)
    os.environ.setdefault("TASK_HISTORY_KEY", test_key_hex)
    os.environ.setdefault("POST_CATEGORY_KEY", test_key_hex)
    os.environ.setdefault("POST_KEY", test_key_hex)
    os.environ.setdefault("MEETING_MINUTES_KEY", test_key_hex)
    # Az inbox két kulcsának különböznie kell (a config elutasítja az azonos kulcsokat).
    os.environ.setdefault("NOTIFICATION_KEY", "1" * 64)
    os.environ.setdefault("NOTIFICATION_DATA_KEY", "2" * 64)


# Set before any test module imports the app config.
_prepare_env()


@pytest.fixture(autouse=True)
def _rate_limit_in_memory(monkeypatch):
    """A tesztek ne egy helyben futó Redisben számoljanak: ott a keretek a futások között is megmaradnának."""
    limiter = importlib.import_module("utils.rate_limiter")
    monkeypatch.setattr(limiter._SharedLimiter, "_redis_down_until", float("inf"))


@pytest.fixture(scope="session")
def app():
    _prepare_env()

    with (
        patch("db.schema_check.check_schema_version", return_value=None),
        patch("conf.default.LoadDefaultConfig.__call__", return_value=True),
    ):
        main_module = importlib.import_module("main")
        main_module = importlib.reload(main_module)

    return main_module.app


@pytest.fixture()
def client(app):
    with TestClient(app) as test_client:
        yield test_client
