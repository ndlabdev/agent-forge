import asyncio
import ipaddress
import socket
from urllib.parse import urlparse


async def check_ssrf(url: str) -> str:
    """Validate URL against SSRF and return a safe resolved IP address.

    Returns the first safe IP so callers can connect directly to it,
    preventing DNS rebinding attacks where a second resolution could
    return a different (private) IP.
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

        # Return first safe IP to prevent DNS rebinding
        return addr

    raise ValueError(f"No valid addresses found for '{hostname}'")
