import ipaddress
import os

from fastapi import Request
from core import AuthenticationError, logger


def _trusted_proxies() -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
    raw = os.getenv("TRUSTED_PROXIES", "127.0.0.1")
    networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    for item in raw.split(","):
        cleaned = item.strip()
        if not cleaned:
            continue
        try:
            network = ipaddress.ip_network(cleaned, strict=False)
            if isinstance(network, (ipaddress.IPv4Network, ipaddress.IPv6Network)
                          ):  # pyright: ignore[reportUnnecessaryIsInstance]
                networks.append(network)
        except ValueError as e:
            logger.warning(False, {"error_type": type(e).__name__, "error_message": str(e)}, "Érvénytelen megbízható proxy bejegyzés kihagyva.")
            continue
    return networks


def _is_trusted_proxy(host: str | None) -> bool:
    """Ellenőrzi, hogy a megadott hoszt cím megbízható proxy-e.

    :param host: Ellenőrizendő IP-cím vagy hosztnév
    :type host: str | None
    :return: True, ha a hoszt megbízható proxy, False egyébként
    :rtype: bool
    """
    if not host:
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return any(address in network for network in _trusted_proxies())


def get_client_ip(request: Request) -> str:
    """Kinyeri a kliens valódi IP-címét a kérésből.

    Megbízható proxy mögött az X-Forwarded-For alapján dönt, egyébként a
    közvetlen kapcsolat hosztcímét adja vissza.

    :param request: A FastAPI kérés objektum
    :type request: Request
    :return: A kliens IP-címe
    :rtype: str
    """
    client_host = request.client.host if request.client else None

    # Az X-Forwarded-For fejlécet csak akkor fogadjuk el, ha a közvetlen peer megbízható proxy
    # (TRUSTED_PROXIES). Különben egy közvetlenül csatlakozó kliens tetszőleges IP-t hamisíthatna,
    # megkerülve a rate-limitet, az IP-tiltást és az audit naplózást.
    if _is_trusted_proxy(client_host):
        # A CF-Connecting-IP-t szándékosan nem olvassuk: csak a Cloudflare írja felül, más proxy változatlanul
        # továbbadja azt, amit a kliens küldött. A Cloudflare az X-Forwarded-For végére is odaírja a kliens címét.
        # A fejléc több sorban is érkezhet (van proxy, amelyik új sort fűz hozzá), ezért mindet összefűzzük.
        forwarded = ",".join(request.headers.getlist("x-forwarded-for"))
        hops = [hop.strip() for hop in forwarded.split(",") if hop.strip()]
        if hops:
            # A lista elejét a kliens írhatja; a proxyk a végére fűznek. Jobbról az első nem megbízható
            # cím a kliens (ugyanígy dönt az uvicorn is).
            return next((hop for hop in reversed(hops) if not _is_trusted_proxy(hop)), hops[0])

    if client_host:
        return client_host
    raise AuthenticationError(ip=False, message="IP nem található", extra={})


class GetIP():
    """Osztály szintű helper a kliens IP-cím lekérésére.

    Használata: ``GetIP(request)`` visszaadja a kliens IP-címét sztringként.
    """
    def __new__(cls, request: Request) -> str:  # type: ignore[misc]
        return get_client_ip(request)  # SECURITY FIX: VULN-008
