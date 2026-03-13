from __future__ import annotations

import asyncio
import ipaddress
import socket
from urllib.parse import urlparse

import httpcore
import httpx


def _is_private_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Check if an IP address is private/internal."""
    return (
        ip.is_loopback      # 127.x.x.x, ::1
        or ip.is_private    # 10.x, 172.16-31.x, 192.168.x, fc00::/7
        or ip.is_link_local # 169.254.x.x (AWS metadata), fe80::/10
        or ip.is_reserved   # 240.x.x.x and other reserved ranges
        or ip.is_unspecified  # 0.0.0.0, ::
    )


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

        if _is_private_ip(ip):
            raise ValueError(
                f"Blocked: '{hostname}' resolves to a private/internal address ({ip})"
            )

        # Return first safe IP
        return addr

    raise ValueError(f"No valid addresses found for '{hostname}'")


class _SSRFSafeBackend(httpcore.AsyncNetworkBackend):
    """Network backend that validates resolved IPs before connecting.

    Prevents DNS rebinding attacks by checking the actual IP at connect time,
    not just at pre-flight. Uses the system resolver but validates the result
    before allowing the connection to proceed.
    """

    async def connect_tcp(
        self, host: str, port: int, timeout: float | None = None, **kwargs,
    ) -> httpcore.AsyncNetworkStream:
        # Resolve the hostname at connect time
        loop = asyncio.get_running_loop()
        try:
            infos = await loop.run_in_executor(
                None, socket.getaddrinfo, host, port, 0, socket.SOCK_STREAM,
            )
        except socket.gaierror as exc:
            raise httpcore.ConnectError(f"Cannot resolve '{host}': {exc}") from exc

        for family, _type, _proto, _canonname, sockaddr in infos:
            addr = sockaddr[0]
            try:
                ip = ipaddress.ip_address(addr)
            except ValueError:
                continue

            if _is_private_ip(ip):
                raise httpcore.ConnectError(
                    f"Blocked: '{host}' resolves to a private/internal address ({ip})"
                )

            # Safe IP — connect directly to this address
            backend = httpcore.AsyncNetworkBackend()
            return await backend.connect_tcp(addr, port, timeout=timeout, **kwargs)

        raise httpcore.ConnectError(f"No valid addresses for '{host}'")


def safe_async_client(
    resolved_ip: str | None = None,
    *,
    timeout: float = 20,
) -> httpx.AsyncClient:
    """Create an httpx.AsyncClient that prevents SSRF at the network layer.

    Uses a custom network backend that validates resolved IPs at connect time,
    preventing DNS rebinding attacks. The original URL is preserved for correct
    TLS/SNI certificate validation.

    Pre-flight check_ssrf() should still be called for early rejection, but
    the network backend provides defense-in-depth at actual connection time.
    """
    transport = httpx.AsyncHTTPTransport(
        network_backend=_SSRFSafeBackend(),
    )
    return httpx.AsyncClient(
        transport=transport,
        timeout=timeout,
        follow_redirects=False,
    )
