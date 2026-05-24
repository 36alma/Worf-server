import ipaddress
import os

from fastapi import Request


def _trusted_proxies() -> list[ipaddress._BaseNetwork]:
    raw = os.getenv("TRUSTED_PROXIES", "127.0.0.1")
    networks: list[ipaddress._BaseNetwork] = []
    for item in raw.split(","):
        cleaned = item.strip()
        if not cleaned:
            continue
        try:
            networks.append(ipaddress.ip_network(cleaned, strict=False))
        except ValueError:
            continue
    return networks


def _is_trusted_proxy(host: str | None) -> bool:
    if not host:
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return any(address in network for network in _trusted_proxies())


def get_client_ip(request: Request) -> str:
    cf_ip = request.headers.get("CF-Connecting-IP")
    if cf_ip:
        return cf_ip.strip()  # SECURITY FIX: VULN-008

    client_host = request.client.host if request.client else None
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded and _is_trusted_proxy(client_host):
        return forwarded.split(",")[0].strip()  # SECURITY FIX: VULN-008

    if client_host:
        return client_host
    return "unknown"

class GetIP():
    def __new__(cls,request:Request):
        return get_client_ip(request)  # SECURITY FIX: VULN-008
