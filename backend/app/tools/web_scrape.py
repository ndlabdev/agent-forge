from typing import Any
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from app.tools._ssrf import check_ssrf
from app.tools.base import Tool

# Tags that never contain useful readable content
_NOISE_TAGS = ["script", "style", "noscript", "nav", "footer", "header", "aside", "form"]
_ALLOWED_SCHEMES = {"http", "https"}
_FETCH_TIMEOUT = 20  # seconds
_MAX_RESPONSE_BYTES = 5 * 1024 * 1024  # 5 MB


class WebScrapeTool(Tool):
    name = "web_scrape"
    description = (
        "Extract readable text from a web page URL. "
        "Use when you have a specific URL and need its content. "
        "Does not execute JavaScript."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "The full URL to scrape (must start with http:// or https://)",
            },
        },
        "required": ["url"],
    }

    async def _run(self, url: str, **kwargs: Any) -> str:
        parsed = urlparse(url)
        if parsed.scheme not in _ALLOWED_SCHEMES:
            raise ValueError(f"URL scheme '{parsed.scheme}' not allowed. Use http or https.")
        resolved_ip = await check_ssrf(url)

        # Connect to resolved IP to prevent SSRF via DNS rebinding / redirect
        safe_url = parsed._replace(
            netloc=f"{resolved_ip}:{parsed.port}" if parsed.port else resolved_ip
        ).geturl()

        headers = {
            "Host": parsed.hostname,
            "User-Agent": "Mozilla/5.0 (compatible; AgentForge/1.0; +https://agentforge.dev)",
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "en-US,en;q=0.9",
        }

        async with httpx.AsyncClient(timeout=_FETCH_TIMEOUT, follow_redirects=False) as client:
            # Stream response to enforce size limit before buffering
            async with client.stream("GET", safe_url, headers=headers) as resp:
                # Inform LLM about redirects (not followed for SSRF safety)
                if 300 <= resp.status_code < 400:
                    location = resp.headers.get("location", "unknown")
                    return (
                        f"Page redirects to: {location}\n"
                        f"Redirects are not followed for security. "
                        f"Try scraping the redirect URL directly."
                    )

                resp.raise_for_status()

                # Check Content-Length header first if available
                content_length = resp.headers.get("content-length")
                if content_length and int(content_length) > _MAX_RESPONSE_BYTES:
                    raise ValueError(f"Response too large ({int(content_length)} bytes). Max: {_MAX_RESPONSE_BYTES}.")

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

                # Detect encoding from response headers
                encoding = resp.charset_encoding or "utf-8"

        soup = BeautifulSoup(raw_body.decode(encoding, errors="replace"), "lxml")

        # Remove noise tags
        for el in soup(_NOISE_TAGS):
            el.decompose()

        # Extract title
        title = soup.title.get_text(strip=True) if soup.title else ""

        # Extract main content (prefer <main> or <article>, fallback to <body>)
        main = soup.find("main") or soup.find("article") or soup.body
        if not main:
            return f"Could not extract content from {url}"

        text = main.get_text(separator="\n", strip=True)

        # Clean up excessive blank lines
        lines = [line for line in text.splitlines() if line.strip()]
        cleaned = "\n".join(lines)

        header = f"URL: {url}\nTitle: {title}\n\n"
        return header + cleaned
