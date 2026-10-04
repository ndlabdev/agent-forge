"""Fetch a web page or PDF and extract its readable text.

Shared by Deep Research and the web_scrape tool. Every request goes through
the SSRF guard (public IPs only — also in DEBUG, where the guard otherwise
lets local MCP servers through — connection pinned to the validated IP, each
redirect re-validated), is capped at 5 MB, and only HTML, plain text and PDF
are accepted.

Main-content extraction uses trafilatura (drops navigation, ads, cookie
banners, comments) and falls back to BeautifulSoup when it finds nothing.
"""

from __future__ import annotations

import asyncio
import io
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

from app.tools._ssrf import normalize_url, resolve_pinned, safe_async_client

_ALLOWED_SCHEMES = {"http", "https"}
_FETCH_TIMEOUT = 20  # seconds
_MAX_RESPONSE_BYTES = 5 * 1024 * 1024
_MAX_REDIRECTS = 5
_MAX_PDF_PAGES = 30
_NOISE_TAGS = ["script", "style", "noscript", "nav", "footer", "header", "aside", "form"]
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; AgentForge/1.0; +https://agentforge.dev)",
    "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.9,text/plain;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,vi;q=0.8",
}


class FetchError(Exception):
    pass


@dataclass
class Page:
    url: str  # final URL after redirects
    title: str
    text: str
    content_type: str  # "html" | "pdf" | "text"


def _charset(declared: str | None) -> str:
    """A usable codec name — servers send things like "utf-8,gbk"."""
    import codecs
    for name in (declared or "").replace(";", ",").split(","):
        name = name.strip().strip('"')
        try:
            if name:
                return codecs.lookup(name).name
        except LookupError:
            continue
    return "utf-8"


async def _download(url: str) -> tuple[bytes, str, str, str]:
    """(body, content_type_header, charset, final_url)."""
    url = normalize_url(url)
    if urlparse(url).scheme not in _ALLOWED_SCHEMES:
        raise FetchError("Only http(s) URLs are allowed")
    try:
        pinned, host, ext = await resolve_pinned(url, allow_private=False)
    except ValueError as exc:
        raise FetchError(str(exc)) from exc

    current_url = url
    async with safe_async_client(timeout=_FETCH_TIMEOUT) as client:
        for _ in range(_MAX_REDIRECTS + 1):
            async with client.stream("GET", pinned, headers={**_HEADERS, "Host": host}, extensions=ext) as resp:
                if 300 <= resp.status_code < 400:
                    location = resp.headers.get("location")
                    if not location:
                        raise FetchError(f"Redirect without Location (HTTP {resp.status_code})")
                    next_url = urljoin(current_url, location)
                    if urlparse(next_url).scheme not in _ALLOWED_SCHEMES:
                        raise FetchError("Redirect to a non-http(s) URL")
                    try:
                        pinned, host, ext = await resolve_pinned(next_url, allow_private=False)
                    except ValueError as exc:
                        raise FetchError(str(exc)) from exc
                    current_url = next_url
                    continue
                if resp.status_code >= 400:
                    raise FetchError(f"HTTP {resp.status_code}")
                declared = resp.headers.get("content-length")
                if declared and declared.isdigit() and int(declared) > _MAX_RESPONSE_BYTES:
                    raise FetchError("Page too large")
                chunks: list[bytes] = []
                size = 0
                async for chunk in resp.aiter_bytes():
                    size += len(chunk)
                    if size > _MAX_RESPONSE_BYTES:
                        raise FetchError("Page too large")
                    chunks.append(chunk)
                return (
                    b"".join(chunks), resp.headers.get("content-type", "").lower(),
                    _charset(resp.charset_encoding), current_url,
                )
    raise FetchError(f"Too many redirects (>{_MAX_REDIRECTS})")


def _html_text(html: str) -> tuple[str, str]:
    """(title, main text) — trafilatura first, BeautifulSoup as fallback."""
    import trafilatura
    from bs4 import BeautifulSoup

    title = ""
    text = trafilatura.extract(
        html, include_comments=False, include_tables=True, include_links=False, favor_recall=True,
    ) or ""
    metadata = trafilatura.extract_metadata(html)
    if metadata and metadata.title:
        title = metadata.title
    if not title or len(text) < 200:
        soup = BeautifulSoup(html, "lxml")
        if not title and soup.title:
            title = soup.title.get_text(strip=True)
        if len(text) < 200:
            for el in soup(_NOISE_TAGS):
                el.decompose()
            main = soup.find("main") or soup.find("article") or soup.body
            if main:
                fallback = "\n".join(line for line in main.get_text("\n", strip=True).splitlines() if line.strip())
                if len(fallback) > len(text):
                    text = fallback
    return title, text


def _pdf_text(body: bytes) -> tuple[str, str]:
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(body))
    title = (reader.metadata.title if reader.metadata and reader.metadata.title else "") or ""
    pages = [(p.extract_text() or "").strip() for p in reader.pages[:_MAX_PDF_PAGES]]
    return title, "\n\n".join(p for p in pages if p)


async def fetch_page(url: str) -> Page:
    """Download *url* and return its readable text. Raises FetchError."""
    body, content_type, charset, final_url = await _download(url)
    if "pdf" in content_type or (not content_type and body[:5] == b"%PDF-"):
        try:
            title, text = await asyncio.to_thread(_pdf_text, body)
        except Exception as exc:
            raise FetchError(f"Unreadable PDF ({type(exc).__name__})") from exc
        kind = "pdf"
    elif "text/html" in content_type or "application/xhtml" in content_type:
        title, text = await asyncio.to_thread(_html_text, body.decode(charset, errors="replace"))
        kind = "html"
    elif "text/plain" in content_type:
        title, text, kind = "", body.decode(charset, errors="replace"), "text"
    else:
        raise FetchError(f"Unsupported content type: {content_type or 'unknown'}")
    text = text.strip()
    if not text:
        raise FetchError("No readable content")
    return Page(url=final_url, title=title.strip(), text=text, content_type=kind)
