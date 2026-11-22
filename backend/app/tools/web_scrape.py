from typing import Any

from app.core.research.fetch import FetchError, fetch_page
from app.tools.base import Tool


class WebScrapeTool(Tool):
    name = "web_scrape"
    parallel_safe = True  # reads only
    description = "Extract readable text from a web page or PDF. Does not run JavaScript."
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
        # SSRF guard, redirects, size cap and main-content extraction live in
        # app.core.research.fetch (shared with Deep Research).
        try:
            page = await fetch_page(url)
        except FetchError as exc:
            raise ValueError(str(exc)) from exc
        return f"{page.title}\n{page.url}\n\n{page.text}" if page.title else f"{page.url}\n\n{page.text}"
