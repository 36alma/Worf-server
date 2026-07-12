import pytest
from conftest import _prepare_env

_prepare_env()

from services.auth.auth_utils.passwordpolicy import PasswordPolicy
from utils.emailcheck import Emailcheck
from utils.fullnamecheck import Fullnamecheck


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


@pytest.mark.unit
@pytest.mark.parametrize(
    "fullname,expected",
    [
        ("Kiss-Nagy Béla", True),  # Hungarian name with hyphen
        ("John Doe", True),  # Basic two names
        ("Jean-Pierre Moreau", True),  # Compound first name
        ("Keller Ábel", True),  # Hungarian accents
        ("Molnár-Nagy Anna", True),  # Hungarian with hyphen
        ("Marie-Claire Dubois", True),  # Compound name
        ("Smith-Johnson Michael", True),  # Compound last name
        ("Invalid", False),  # Single name - should fail
        ("Test123 Name", False),  # Numbers - should fail
        ("John", False),  # Single word - should fail
    ],
)
def test_fullname_validation(fullname: str, expected: bool) -> None:
    assert Fullnamecheck(fullname) is expected
