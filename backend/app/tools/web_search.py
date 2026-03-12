import asyncio
from typing import Any

from ddgs import DDGS

from app.tools.base import Tool

MAX_RESULTS = 10


class WebSearchTool(Tool):
    name = "web_search"
    description = (
        "Search the web for current information using DuckDuckGo. "
        "Returns titles, URLs, and snippets. "
        "Use when you need to find information but don't have a specific URL."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The search query",
            },
            "max_results": {
                "type": "integer",
                "description": f"Number of results to return (1-{MAX_RESULTS}). Default: 5.",
                "default": 5,
            },
        },
        "required": ["query"],
    }

    async def _run(self, query: str, max_results: int = 5, **kwargs: Any) -> str:
        n = min(max(1, max_results), MAX_RESULTS)

        def _search() -> list[dict]:
            with DDGS() as ddgs:
                return list(ddgs.text(query, max_results=n))

        results: list[dict] = await asyncio.get_running_loop().run_in_executor(None, _search)

        if not results:
            return f"No results found for: {query}"

        lines = [f"Search results for '{query}':\n"]
        for i, r in enumerate(results, 1):
            lines.append(
                f"{i}. **{r.get('title', 'No title')}**\n"
                f"   URL: {r.get('href', '')}\n"
                f"   {r.get('body', '')}"
            )

        return "\n\n".join(lines)
