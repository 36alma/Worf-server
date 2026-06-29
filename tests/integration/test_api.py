import pytest


@pytest.mark.integration
def test_docs_endpoint_success(client) -> None:
    response = client.get("/docs")
    assert response.status_code == 200
    assert "text/html" in response.headers.get("content-type", "")


@pytest.mark.integration
def test_unknown_endpoint_returns_404(client) -> None:
    response = client.get("/this-endpoint-does-not-exist")
    assert response.status_code == 404
