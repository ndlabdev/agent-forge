from typing import Any

from app.core.research.search import provider_name, search
from app.tools.base import Tool

MAX_RESULTS = 10


class WebSearchTool(Tool):
    name = "web_search"
    parallel_safe = True  # reads only
    description = "Search the web. Returns titles, URLs, and snippets."
    input_schema = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
            },
            "max_results": {
                "type": "integer",
                "minimum": 1,
                "maximum": MAX_RESULTS,
                "default": 5,
            },
        },
        "required": ["query"],
    }

    async def _run(self, query: str, max_results: int = 5, **kwargs: Any) -> str:
        # Same search as Deep Research: the configured search API (Tavily /
        # Brave), or ddgs with throttling and an engine fallback. A bare ddgs
        # call here was refused or returned unrelated pages for most queries.
        results = await search(query, min(max(1, max_results), MAX_RESULTS))
        if not results:
            if provider_name() == "ddgs":
                return "No results (the free search engine may be refusing requests — try again later)."
            return "No results."
        return "\n".join(f"{i}. {r.title} — {r.url}\n   {r.snippet}" for i, r in enumerate(results, 1))
