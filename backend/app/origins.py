"""Which browser origins may talk to the API.

The frontend calls the API through a relative path (/api) on the same host, so
normal use is same-origin. This policy restricts everything else to:

* localhost / loopback,
* the networks in HENA_CORS_NETWORKS (default: loopback + Tailscale 100.64.0.0/10;
  add your LAN, e.g. 192.168.1.0/24, in .env),
* host names in HENA_CORS_HOSTS ("localhost" by default; a leading dot allows
  sub-domains, e.g. ".tail1234.ts.net" for Tailscale MagicDNS names).

It is used both for CORS response headers and by the server-side guard, which
rejects state-changing requests from any other Origin.
"""

import ipaddress
from functools import lru_cache
from urllib.parse import urlsplit

from starlette.middleware.cors import CORSMiddleware

from app.config import get_settings

Network = ipaddress.IPv4Network | ipaddress.IPv6Network


def _split(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


@lru_cache
def _policy(networks: str, hosts: str) -> tuple[tuple[Network, ...], tuple[str, ...]]:
    nets = tuple(ipaddress.ip_network(n, strict=False) for n in _split(networks))
    return nets, tuple(h.lower() for h in _split(hosts))


def is_allowed_origin(origin: str | None) -> bool:
    if not origin:
        return False
    try:
        parts = urlsplit(origin)
    except ValueError:
        return False
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    if parts.path not in ("", "/") or parts.query or parts.username:
        return False

    s = get_settings()
    networks, hosts = _policy(s.cors_networks, s.cors_hosts)
    host = parts.hostname.lower()
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return any(host == h or (h.startswith(".") and host.endswith(h)) for h in hosts)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return any(ip in net for net in networks)


class NetworkCORSMiddleware(CORSMiddleware):
    """CORS restricted by network/host instead of a fixed origin list."""

    def is_allowed_origin(self, origin: str) -> bool:  # noqa: D102
        return is_allowed_origin(origin)
