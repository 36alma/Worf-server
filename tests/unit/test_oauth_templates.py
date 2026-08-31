"""Az OAuth consent UI és a FastAPI form-végpontok szerződése."""
from pathlib import Path


_TEMPLATES = Path(__file__).resolve().parents[2] / "app" / "conf" / "templates" / "oauth"


def _template(name: str) -> str:
    return (_TEMPLATES / name).read_text(encoding="utf-8")


def test_login_template_posts_the_fields_expected_by_authenticate_endpoint():
    html = _template("login.html")

    assert 'action="/oauth/authorize/authenticate"' in html
    for field in ("request_id", "email", "password"):
        assert f'name="{field}"' in html


def test_mfa_template_posts_the_fields_expected_by_verify_mfa_endpoint():
    html = _template("mfa.html")

    assert 'action="/oauth/authorize/verify-mfa"' in html
    for field in ("request_id", "totp_number"):
        assert f'name="{field}"' in html


def test_consent_template_submits_exactly_one_action_value():
    html = _template("consent.html")

    assert 'action="/oauth/authorize/consent"' in html
    assert 'name="request_id"' in html
    assert html.count('name="action"') == 2
    assert "hidden.name = 'action'" not in html
