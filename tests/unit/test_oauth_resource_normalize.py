"""services.oauth.resource.normalize_resource — RFC 8707 trailing-slash tolerance.

Regression coverage: an MCP client (observed: Claude Code) echoed our discovery
document's `resource` (no trailing slash) back as `resource=https://host/` (with
one) in the `/oauth/authorize` request. Without normalizing at the point the
value enters the system, the issued token's `aud` carried the trailing slash
while the resource server validated against the trailing-slash-free canonical
form -> every token from that flow failed audience validation on first use.
"""
import importlib

from conftest import _prepare_env

_prepare_env()

resource = importlib.import_module("services.oauth.resource")


def test_strips_single_trailing_slash():
    assert resource.normalize_resource("https://host") == "https://host"
    assert resource.normalize_resource("https://host/") == "https://host"


def test_strips_trailing_slash_on_subpath():
    assert resource.normalize_resource("https://host/mcp") == "https://host/mcp"
    assert resource.normalize_resource("https://host/mcp/") == "https://host/mcp"


def test_bare_slash_is_not_reduced_to_empty_string():
    assert resource.normalize_resource("/") == "/"
