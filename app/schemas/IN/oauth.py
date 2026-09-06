from pydantic import ConfigDict, Field

from schemas.IN.bearer import Bearer


class ListOAuthClients(Bearer):
    # SECURITY (defense-in-depth): ismeretlen mezők tiltása a bemeneten.
    model_config = ConfigDict(extra="forbid")

    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=50, ge=1, le=200)
    include_revoked: bool = False


class RevokeOAuthClient(Bearer):
    model_config = ConfigDict(extra="forbid")

    client_id: str = Field(..., description="A visszavonandó OAuth kliens client_id-ja.")


class CIMDClientDenylistAction(Bearer):
    """CIMD (docs/oauth_cimd_migration_terv_hu.md) admin denylist — a `client_id_url`
    tetszőleges https URL lehet, nem szükséges, hogy korábban valaha is sikeresen
    lekérésre került legyen (preventív tiltás is lehetséges)."""
    model_config = ConfigDict(extra="forbid")

    client_id_url: str = Field(..., description="A (le)tiltandó CIMD client_id URL.")
