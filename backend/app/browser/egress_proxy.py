"""Egress proxy for the Browser Agent (docs/features/browser-agent.md §3).

The browser container sits on an internal docker network with no route out;
this proxy is its only way to the Internet. For every connection it:
- allows only ports 80 / 443 (CONNECT for HTTPS, absolute-form for HTTP);
- resolves the host itself and refuses if ANY address isn't public
  (loopback, private, link-local / cloud metadata, CGNAT, multicast, reserved,
  IPv4-mapped IPv6…);
- connects to the address it checked — the browser never resolves names, so
  DNS rebinding can't swap in an internal address after the check.

Run: python app/browser/egress_proxy.py  (stdlib only — the container gets no app
config or secrets; port BROWSER_PROXY_PORT, default 8888)
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import os
import socket
from urllib.parse import urlsplit

logger = logging.getLogger("egress_proxy")

ALLOWED_PORTS = {80, 443}
MAX_HEADER_BYTES = 32 * 1024
CONNECT_TIMEOUT = 10
IDLE_TIMEOUT = 120
MAX_CONNECTIONS = 256


class Blocked(Exception):
    pass


def public_address(addr: str) -> bool:
    ip = ipaddress.ip_address(addr.split("%", 1)[0])
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if ip.version == 6 and ip.sixtofour:
        ip = ip.sixtofour
    return ip.is_global and not ip.is_multicast


async def resolve_public(host: str, port: int) -> list[tuple]:
    """Address infos for host:port, all public — else Blocked."""
    if port not in ALLOWED_PORTS:
        raise Blocked(f"port {port} is not allowed")
    host = host.strip("[]")
    if not host or host.lower() in ("localhost",) or host.lower().endswith((".localhost", ".internal", ".local")):
        raise Blocked(f"host '{host}' is internal")
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise Blocked(f"cannot resolve '{host}'")
    if not infos:
        raise Blocked(f"cannot resolve '{host}'")
    for info in infos:
        if not public_address(info[4][0]):
            raise Blocked(f"'{host}' resolves to a non-public address ({info[4][0]})")
    return infos


async def open_upstream(infos: list[tuple]) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    last: Exception | None = None
    for family, _type, _proto, _canon, sockaddr in infos:
        try:
            return await asyncio.wait_for(
                asyncio.open_connection(sockaddr[0], sockaddr[1], family=family), CONNECT_TIMEOUT)
        except (OSError, asyncio.TimeoutError) as exc:
            last = exc
    raise ConnectionError(f"upstream unreachable: {last}")


async def pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter, counter: list[int] | None = None) -> None:
    try:
        while True:
            data = await asyncio.wait_for(reader.read(65536), IDLE_TIMEOUT)
            if not data:
                break
            if counter is not None:
                counter[0] += len(data)
            writer.write(data)
            await writer.drain()
    except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError):
        pass
    finally:
        try:
            writer.close()
        except OSError:
            pass


def _reply(writer: asyncio.StreamWriter, status: str, text: str = "") -> None:
    body = text.encode()
    writer.write(f"HTTP/1.1 {status}\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: {len(body)}\r\n"
                 f"Connection: close\r\n\r\n".encode() + body)


_slots = asyncio.Semaphore(MAX_CONNECTIONS)


async def handle(client_r: asyncio.StreamReader, client_w: asyncio.StreamWriter) -> None:
    async with _slots:
        try:
            head = await asyncio.wait_for(client_r.readuntil(b"\r\n\r\n"), CONNECT_TIMEOUT)
        except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, asyncio.TimeoutError, OSError):
            client_w.close()
            return
        lines = head.decode("latin-1").split("\r\n")
        try:
            method, target, version = lines[0].split(" ", 2)
        except ValueError:
            _reply(client_w, "400 Bad Request")
            client_w.close()
            return
        try:
            if method.upper() == "CONNECT":
                host, _, port_s = target.rpartition(":")
                port = int(port_s)
                if port != 443:
                    raise Blocked(f"CONNECT to port {port} is not allowed")
                infos = await resolve_public(host, port)
                up_r, up_w = await open_upstream(infos)
                client_w.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
                await client_w.drain()
            else:
                parts = urlsplit(target)
                if parts.scheme != "http" or not parts.hostname:
                    raise Blocked("only http:// URLs (or CONNECT for https)")
                port = parts.port or 80
                infos = await resolve_public(parts.hostname, port)
                up_r, up_w = await open_upstream(infos)
                path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
                headers = [h for h in lines[1:] if h and not h.lower().startswith(("proxy-", "connection:"))]
                # One request per upstream connection: the next request on this
                # client connection could name another host.
                request = "\r\n".join([f"{method} {path} {version}", *headers, "Connection: close", "", ""])
                up_w.write(request.encode("latin-1"))
                await up_w.drain()
        except Blocked as exc:
            logger.warning("egress_blocked target=%s reason=%s", target[:200], exc)
            _reply(client_w, "403 Forbidden", f"Blocked by AgentForge: {exc}")
            client_w.close()
            return
        except (ConnectionError, ValueError) as exc:
            _reply(client_w, "502 Bad Gateway", f"Upstream error: {exc}")
            client_w.close()
            return
        started, sent, received = asyncio.get_running_loop().time(), [0], [0]
        logger.debug("tunnel_open target=%s", target[:200])
        await asyncio.gather(pipe(client_r, up_w, sent), pipe(up_r, client_w, received))
        logger.debug("tunnel_closed target=%s sent=%d received=%d seconds=%.1f",
                     target[:200], sent[0], received[0], asyncio.get_running_loop().time() - started)


async def main() -> None:
    port = int(os.environ.get("BROWSER_PROXY_PORT", "8888"))
    server = await asyncio.start_server(handle, "0.0.0.0", port, limit=MAX_HEADER_BYTES)
    logger.info("egress_proxy listening port=%d", port)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    logging.basicConfig(level=os.environ.get("BROWSER_PROXY_LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s | %(message)s")
    asyncio.run(main())
