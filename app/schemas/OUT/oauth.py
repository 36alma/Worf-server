from pydantic import BaseModel


class OAuthClientAdminEntry(BaseModel):
    client_id: str
    name: str
    client_type: str | None
    token_endpoint_auth_method: str | None
    grant_types: list[str]
    scopes: list[str]
    redirect_uris: list[str]
    revoked: bool
    is_dynamically_registered: bool
    created_at: str | None
    client_id_issued_at: int | None


class OAuthClientListResponse(BaseModel):
    items: list[OAuthClientAdminEntry]
    total: int
    offset: int
    limit: int


class OAuthClientRevokeResponse(BaseModel):
    client_id: str
    revoked: bool


class CIMDClientDenylistResponse(BaseModel):
    client_id_url: str
    denied: bool
