import pytest
from conftest import _prepare_env

_prepare_env()

from services.auth.auth_utils.passwordpolicy import PasswordPolicy
from utils.emailcheck import Emailcheck


@pytest.mark.unit
@pytest.mark.parametrize(
    "email,expected",
    [
        ("user@example.com", True),
        ("invalid-email", False),
        ("missing.domain@localhost", False),
    ],
)
def test_emailcheck_validation(email: str, expected: bool) -> None:
    assert Emailcheck(email) is expected


@pytest.mark.unit
@pytest.mark.parametrize(
    "password,expected_errors",
    [
        ("Abcd1234!", []),
        ("short", ["min_length_8", "missing_upper", "missing_digit", "missing_symbol"]),
    ],
)
def test_password_policy_errors(password: str, expected_errors: list[str]) -> None:
    assert PasswordPolicy(password) == expected_errors
