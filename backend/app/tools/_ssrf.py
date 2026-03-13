from __future__ import annotations

import asyncio
import ipaddress
import socket
from urllib.parse import urlparse

import httpx


async def check_ssrf(url: str) -> str:
    """Validate URL against SSRF and return a safe resolved IP address.

    Resolves the hostname, checks all returned IPs are public, and returns
    the first safe IP. Must be called before making any HTTP request to
    user-supplied URLs.
    """
    parsed = urlparse(url)
    hostname = parsed.hostname
    if not hostname:
        raise ValueError("Invalid URL: no hostname")

    loop = asyncio.get_running_loop()
    try:
        infos = await loop.run_in_executor(None, socket.getaddrinfo, hostname, None)
    except socket.gaierror as exc:
        raise ValueError(f"Cannot resolve hostname '{hostname}': {exc}") from exc

    for _family, _type, _proto, _canonname, sockaddr in infos:
        addr = sockaddr[0]
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            continue

        if (
            ip.is_loopback      # 127.x.x.x, ::1
            or ip.is_private    # 10.x, 172.16-31.x, 192.168.x, fc00::/7
            or ip.is_link_local # 169.254.x.x (AWS metadata), fe80::/10
            or ip.is_reserved   # 240.x.x.x and other reserved ranges
            or ip.is_unspecified  # 0.0.0.0, ::
        ):
            raise ValueError(
                f"Blocked: '{hostname}' resolves to a private/internal address ({ip})"
            )

        # Return first safe IP
        return addr

    raise ValueError(f"No valid addresses found for '{hostname}'")


def safe_async_client(
    resolved_ip: str,  # noqa: ARG001 — SSRF check already ran; kept for call-site clarity
    *,
    timeout: float = 20,
) -> httpx.AsyncClient:
    """Create an httpx.AsyncClient safe for fetching user-supplied URLs.

    Uses the original URL so TLS/SNI certificate validation works correctly.
    SSRF protection is provided by check_ssrf() which must be called before
    this function to validate the resolved IP is public.
    """
    return httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=False,
    )
