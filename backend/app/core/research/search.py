"""Web search for Deep Research, behind one interface.

- **ddgs** (default, free, no key): scrapes public search engines, which
  throttle automated traffic. Measured from the docker network: brave,
  mojeek, yahoo, google and wikipedia failed on every query; duckduckgo
  answered about half the queries and bing some of the rest; bursts of
  parallel queries (including ddgs' own "auto" fan-out) got everything
  refused. So searches are serialized process-wide with a minimum gap, and a
  refused query is retried on the other engine after a pause. Fine for
  development; production should use a search API.
- **tavily** / **brave**: paid search APIs, used when RESEARCH_SEARCH_PROVIDER
  names them and their key is set.

A failed search returns [] — research continues with the other queries.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

from app.config import get_settings

logger = logging.getLogger(__name__)

_TIMEOUT_SECONDS = 20
# Tried in order when a ddgs search is empty or refused, with a pause between.
_DDGS_ATTEMPTS = ("duckduckgo", "bing", "duckduckgo", "bing")
_DDGS_RETRY_PAUSE = 2.5
_DDGS_MIN_GAP = 1.0  # seconds between any two ddgs requests in this process
_ddgs_lock: asyncio.Lock | None = None
_ddgs_last = 0.0


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str


_TRACKING = re.compile(r"^(utm_[a-z]+|fbclid|gclid|ref|ref_src)$", re.I)


def canonical_url(url: str) -> str:
    """Comparable form of a URL: lowercase host without www, no fragment,
    no tracking parameters, no trailing slash."""
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower().removeprefix("www.")
    query = "&".join(
        kv for kv in parts.query.split("&") if kv and not _TRACKING.match(kv.split("=", 1)[0])
    )
    path = parts.path.rstrip("/") or ""
    return urlunsplit((parts.scheme.lower() or "https", host, path, query, ""))


def domain(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def _ddgs_search(query: str, n: int, backend: str) -> list[dict]:
    from ddgs import DDGS
    with DDGS(timeout=_TIMEOUT_SECONDS) as client:
        return list(client.text(query, max_results=n, backend=backend))


async def _throttled_ddgs(query: str, n: int, backend: str) -> list[dict]:
    """One ddgs request, never concurrent with another and at least
    _DDGS_MIN_GAP after the previous one (engines refuse bursts)."""
    global _ddgs_lock, _ddgs_last
    if _ddgs_lock is None:
        _ddgs_lock = asyncio.Lock()
    async with _ddgs_lock:
        wait = _ddgs_last + _DDGS_MIN_GAP - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            return await asyncio.to_thread(_ddgs_search, query, n, backend)
        finally:
            _ddgs_last = time.monotonic()


async def _search_ddgs(query: str, n: int) -> list[SearchResult]:
    for attempt, backend in enumerate(_DDGS_ATTEMPTS):
        if attempt:
            await asyncio.sleep(_DDGS_RETRY_PAUSE)
        try:
            rows = await _throttled_ddgs(query, n, backend)
        except Exception as exc:  # ddgs raises on "No results found" too
            logger.debug("ddgs_search_failed backend=%s err=%s", backend, type(exc).__name__)
            rows = []
        results = [
            SearchResult(r.get("title") or "", r.get("href") or "", r.get("body") or "")
            for r in rows if (r.get("href") or "").startswith(("http://", "https://"))
        ]
        if results:
            return results
    logger.info("ddgs_search_empty query=%r", query[:80])
    return []


async def _search_tavily(query: str, n: int) -> list[SearchResult]:
    import httpx
    async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
        resp = await client.post(
            "https://api.tavily.com/search",
            headers={"Authorization": f"Bearer {get_settings().TAVILY_API_KEY}"},
            json={"query": query, "max_results": n, "search_depth": "basic"},
        )
        resp.raise_for_status()
        data = resp.json()
    return [
        SearchResult(r.get("title") or "", r.get("url") or "", r.get("content") or "")
        for r in data.get("results") or [] if r.get("url")
    ]


async def _search_brave(query: str, n: int) -> list[SearchResult]:
    import httpx
    async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
        resp = await client.get(
            "https://api.search.brave.com/res/v1/web/search",
            headers={"Accept": "application/json", "X-Subscription-Token": get_settings().BRAVE_SEARCH_API_KEY},
            params={"q": query, "count": min(n, 20)},
        )
        resp.raise_for_status()
        data = resp.json()
    return [
        SearchResult(r.get("title") or "", r.get("url") or "", r.get("description") or "")
        for r in (data.get("web") or {}).get("results") or [] if r.get("url")
    ]


def provider_name() -> str:
    s = get_settings()
    choice = s.RESEARCH_SEARCH_PROVIDER.strip().lower()
    if choice == "tavily" and s.TAVILY_API_KEY:
        return "tavily"
    if choice == "brave" and s.BRAVE_SEARCH_API_KEY:
        return "brave"
    return "ddgs"


_PROVIDERS = {"ddgs": _search_ddgs, "tavily": _search_tavily, "brave": _search_brave}


async def search(query: str, n: int = 8) -> list[SearchResult]:
    """Up to *n* results, duplicates removed; [] on failure."""
    provider = provider_name()
    try:
        results = await _PROVIDERS[provider](query, n)
    except Exception as exc:
        logger.warning("research_search_failed provider=%s err=%s", provider, type(exc).__name__)
        return []
    seen: set[str] = set()
    unique = []
    for r in results:
        key = canonical_url(r.url)
        if key not in seen:
            seen.add(key)
            unique.append(r)
    return unique[:n]
