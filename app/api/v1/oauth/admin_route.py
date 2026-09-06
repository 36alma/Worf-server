"""GET/POST /v1/oauth/admin/clients — OAuth kliens admin-lifecycle (lista + visszavonás).

RFC 7591 DCR-lel regisztrált (és kézzel létrehozott) OAuth-kliensek admin-oldali
láthatósága és kézi visszavonása — a `/oauth/register` publikus végpont miatti
kontrollálatlan `oauth_clients` tábla-növekedés elleni védelem kiegészítése az
automatikus takarítás (services/scheduler.py) mellett. Lásd services/oauth/client_admin.py.
"""
from fastapi import APIRouter, Depends, Request

from core import RecordNotFoundError, logger
from schemas.IN import CIMDClientDenylistAction, ListOAuthClients, RevokeOAuthClient
from schemas.OUT import (
    CIMDClientDenylistResponse, OAuthClientAdminEntry, OAuthClientListResponse,
    OAuthClientRevokeResponse,
)
from services.oauth import cimd, client_admin
from services.permissions import RequiredPermissions
from utils import GetIP
from utils.rate_limiter import rate_limit

app = APIRouter(prefix="/v1/oauth", tags=["OAuth Admin"])


class OAuth_Admin_Route:
    def __init__(self) -> None:
        logger.debug(True, "OAuth_Admin_Route initialized")
        self._register()

    def _register(self) -> None:
        @app.get(
            "/admin/clients",
            response_model=OAuthClientListResponse,
            dependencies=[Depends(rate_limit(60, 5))],
            summary="OAuth kliensek listázása (admin)",
            description=(
                "Regisztrált OAuth-kliensek (DCR + kézi) lapozott listája admin "
                "jogosultsággal. Alapból csak az aktív (nem visszavont) klienseket "
                "adja vissza."
            ),
        )
        @RequiredPermissions('oauth.client.list.admin')
        def list_clients(  # pyright: ignore[reportUnusedFunction]
            user: ListOAuthClients, request: Request,
        ):
            items, total = client_admin.list_clients(
                offset=user.offset, limit=user.limit, include_revoked=user.include_revoked)
            return OAuthClientListResponse(
                items=[OAuthClientAdminEntry.model_validate(item) for item in items],
                total=total, offset=user.offset, limit=user.limit)

        @app.post(
            "/admin/clients/revoke",
            response_model=OAuthClientRevokeResponse,
            dependencies=[Depends(rate_limit(30, 5))],
            summary="OAuth kliens visszavonása (admin)",
            description=(
                "Egy OAuth-kliens azonnali hatályú visszavonása admin jogosultsággal — "
                "a klienst ÉS minden hozzá kiadott élő access/refresh tokent visszavon."
            ),
        )
        @RequiredPermissions('oauth.client.revoke.admin')
        def revoke_client(  # pyright: ignore[reportUnusedFunction]
            user: RevokeOAuthClient, request: Request,
        ):
            ip = GetIP(request)
            ok = client_admin.revoke_client(ip, user.client_id)
            if not ok:
                raise RecordNotFoundError(
                    ip=ip, message=f"Ismeretlen OAuth kliens: {user.client_id}")
            return OAuthClientRevokeResponse(client_id=user.client_id, revoked=True)

        @app.post(
            "/admin/cimd-clients/deny",
            response_model=CIMDClientDenylistResponse,
            dependencies=[Depends(rate_limit(30, 5))],
            summary="CIMD kliens denylistre tétele (admin)",
            description=(
                "Egy CIMD (Client ID Metadata Document) client_id URL denylistre tétele — "
                "a fetch ezután mindig elutasítja, és a cache-elt bejegyzés is azonnal "
                "törlődik. Ld. docs/oauth_cimd_migration_terv_hu.md. Preventív tiltás is "
                "lehetséges (a client_id-nek nem kellett korábban sikeresen lekérve lennie)."
            ),
        )
        @RequiredPermissions('oauth.cimd.deny.admin')
        def deny_cimd_client(  # pyright: ignore[reportUnusedFunction]
            user: CIMDClientDenylistAction, request: Request,
        ):
            cimd.deny(user.client_id_url)
            return CIMDClientDenylistResponse(client_id_url=user.client_id_url, denied=True)

        @app.post(
            "/admin/cimd-clients/undeny",
            response_model=CIMDClientDenylistResponse,
            dependencies=[Depends(rate_limit(30, 5))],
            summary="CIMD kliens levétele a denylistről (admin)",
        )
        @RequiredPermissions('oauth.cimd.deny.admin')
        def undeny_cimd_client(  # pyright: ignore[reportUnusedFunction]
            user: CIMDClientDenylistAction, request: Request,
        ):
            cimd.undeny(user.client_id_url)
            return CIMDClientDenylistResponse(client_id_url=user.client_id_url, denied=False)


oauth_admin_route = OAuth_Admin_Route()
