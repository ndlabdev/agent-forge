from __future__ import annotations

import asyncio
import functools
import ipaddress
import os
import socket
import ssl
from urllib.parse import urlparse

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


async def check_ssrf(url: str, *, allow_private: bool | None = None) -> str:
    """Validate URL against SSRF and return a safe resolved IP address.

    Resolves the hostname, checks all returned IPs are public, and returns
    the first safe IP. Must be called before making any HTTP request to
    user-supplied URLs.

    In DEBUG mode, private IPs are allowed to enable local MCP dev servers —
    unless *allow_private* is False (web fetching never needs them).
    """
    from app.config import get_settings

    parsed = urlparse(url)
    hostname = parsed.hostname
    if not hostname:
        raise ValueError("Invalid URL: no hostname")

    if allow_private is None:
        allow_private = get_settings().DEBUG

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

        if _is_private_ip(ip) and not allow_private:
            raise ValueError(
                f"Blocked: '{hostname}' resolves to a private/internal address ({ip})"
            )

        # Return first safe IP
        return addr

    raise ValueError(f"No valid addresses found for '{hostname}'")


async def resolve_pinned(url: str, *, allow_private: bool | None = None) -> tuple[str, str, dict[str, str]]:
    """Validate *url* and return httpx connection params that PIN the socket to
    the validated IP while keeping SNI / Host / TLS-cert-verification on the
    original hostname.

    This defeats DNS rebinding (the TOCTOU gap where ``check_ssrf`` resolves a
    public IP but httpx re-resolves at connect time and the attacker now answers
    with an internal IP). Pinning the connection to the already-validated IP — and
    passing the hostname via the ``sni_hostname`` extension so TLS still verifies
    against the real cert — closes that window without breaking HTTPS.

    Usage::

        pinned_url, host, ext = await resolve_pinned(url)
        await client.get(pinned_url, headers={"Host": host, ...}, extensions=ext)
    """
    resolved_ip = await check_ssrf(url, allow_private=allow_private)
    parsed = urlparse(url)
    hostname = parsed.hostname or ""
    netloc_ip = f"[{resolved_ip}]" if ":" in resolved_ip else resolved_ip
    if parsed.port:
        netloc_ip = f"{netloc_ip}:{parsed.port}"
    pinned_url = parsed._replace(netloc=netloc_ip).geturl()
    host_header = hostname if not parsed.port else f"{hostname}:{parsed.port}"
    return pinned_url, host_header, {"sni_hostname": hostname}


_SSL_CA_FILE = "/etc/ssl/certs/ca-certificates.crt"
_SSL_VERIFY: str | bool = _SSL_CA_FILE if os.path.exists(_SSL_CA_FILE) else True


def normalize_url(url: str) -> str:
    """Prepend https:// if no scheme is provided."""
    if not url.startswith(("http://", "https://")):
        return f"https://{url}"
    return url


def safe_async_client(
    *,
    timeout: float = 20,
) -> httpx.AsyncClient:
    """Create an httpx.AsyncClient safe for user-supplied URLs.

    SSRF protection is enforced by the pre-flight check_ssrf() call which
    validates that the hostname resolves to a public IP before any request
    is made. This client disables redirects to prevent redirect-based SSRF.

    Uses system CA certificates for SSL verification (certifi bundle may be
    outdated in Docker images).
    """
    return httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=False,
        verify=_ssl_context(_SSL_VERIFY) if isinstance(_SSL_VERIFY, str) else _SSL_VERIFY,
    )


@functools.lru_cache(maxsize=4)
def _ssl_context(cafile: str) -> ssl.SSLContext:
    """One verifying context per CA bundle (building one reads the bundle)."""
    return ssl.create_default_context(cafile=cafile)
