import asyncio
from typing import Any
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from app.tools._ssrf import normalize_url, resolve_pinned, safe_async_client
from app.tools.base import Tool

# Tags that never contain useful readable content
_NOISE_TAGS = ["script", "style", "noscript", "nav", "footer", "header", "aside", "form"]
_ALLOWED_SCHEMES = {"http", "https"}
_FETCH_TIMEOUT = 20  # seconds
_MAX_RESPONSE_BYTES = 5 * 1024 * 1024  # 5 MB
_MAX_REDIRECTS = 5


class WebScrapeTool(Tool):
    name = "web_scrape"
    description = "Extract readable text from a web page. Does not run JavaScript."
    input_schema = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
            },
        },
        "required": ["url"],
    }

    async def _run(self, url: str, **kwargs: Any) -> str:
        url = normalize_url(url)
        parsed = urlparse(url)
        if parsed.scheme not in _ALLOWED_SCHEMES:
            raise ValueError(f"URL scheme '{parsed.scheme}' not allowed. Use http or https.")
        # Pin the connection to the validated IP (defeats DNS rebinding).
        pinned_url, host_header, extensions = await resolve_pinned(url)

        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; AgentForge/1.0; +https://agentforge.dev)",
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "en-US,en;q=0.9",
        }

        # Follow redirects manually — each hop validated against SSRF
        current_url = url
        current_pinned = pinned_url
        current_host = host_header
        current_ext = extensions
        async with safe_async_client(timeout=_FETCH_TIMEOUT) as client:
            for _ in range(_MAX_REDIRECTS):
                hop_headers = {**headers, "Host": current_host}
                async with client.stream("GET", current_pinned, headers=hop_headers, extensions=current_ext) as resp:
                    if 300 <= resp.status_code < 400:
                        location = resp.headers.get("location")
                        if not location:
                            raise ValueError(f"Redirect with no Location header (HTTP {resp.status_code})")
                        # Resolve relative redirects
                        next_url = urljoin(current_url, location)
                        next_parsed = urlparse(next_url)
                        if next_parsed.scheme not in _ALLOWED_SCHEMES:
                            raise ValueError(f"Redirect to disallowed scheme: {next_parsed.scheme}")
                        # Re-pin the redirect target
                        current_pinned, current_host, current_ext = await resolve_pinned(next_url)
                        current_url = next_url
                        continue

                    resp.raise_for_status()

                    content_length = resp.headers.get("content-length")
                    if content_length:
                        try:
                            cl = int(content_length)
                        except ValueError:
                            cl = 0
                        if cl > _MAX_RESPONSE_BYTES:
                            raise ValueError(f"Response too large ({cl} bytes). Max: {_MAX_RESPONSE_BYTES}.")

                    # Read with size limit
                    chunks: list[bytes] = []
                    total_size = 0
                    async for chunk in resp.aiter_bytes():
                        total_size += len(chunk)
                        if total_size > _MAX_RESPONSE_BYTES:
                            raise ValueError(f"Response too large (>{_MAX_RESPONSE_BYTES // 1024 // 1024}MB).")
                        chunks.append(chunk)
                    raw_body = b"".join(chunks)

                    content_type = resp.headers.get("content-type", "")
                    if "text/html" not in content_type and "text/plain" not in content_type:
                        raise ValueError(f"Unsupported content type: {content_type}")

                    encoding = resp.charset_encoding or "utf-8"
                    break
            else:
                raise ValueError(f"Too many redirects (>{_MAX_REDIRECTS})")

        def _parse_html() -> tuple[str, str | None]:
            soup = BeautifulSoup(raw_body.decode(encoding, errors="replace"), "lxml")

            # Remove noise tags
            for el in soup(_NOISE_TAGS):
                el.decompose()

            # Extract title
            title = soup.title.get_text(strip=True) if soup.title else ""

            # Extract main content (prefer <main> or <article>, fallback to <body>)
            main = soup.find("main") or soup.find("article") or soup.body
            if not main:
                return title, None

            text = main.get_text(separator="\n", strip=True)

            # Clean up excessive blank lines
            lines = [line for line in text.splitlines() if line.strip()]
            return title, "\n".join(lines)

        loop = asyncio.get_running_loop()
        title, cleaned = await loop.run_in_executor(None, _parse_html)

        if cleaned is None:
            return f"No extractable content at {url}"

        return f"{title}\n{current_url}\n\n{cleaned}" if title else f"{current_url}\n\n{cleaned}"
