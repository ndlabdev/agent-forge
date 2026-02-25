from app.tools.base import Tool
from app.tools.email_send import EmailSendTool
from app.tools.file_create import FileCreateTool
from app.tools.http_request import HttpRequestTool
from app.tools.web_scrape import WebScrapeTool
from app.tools.web_search import WebSearchTool

# All available tools — keyed by tool name
_REGISTRY: dict[str, Tool] = {
    "web_search": WebSearchTool(),
    "web_scrape": WebScrapeTool(),
    "http_request": HttpRequestTool(),
    "email_send": EmailSendTool(),
    "file_create": FileCreateTool(),
}

ALL_TOOL_NAMES: list[str] = list(_REGISTRY.keys())


def get_tools(names: list[str]) -> list[Tool]:
    """Return Tool instances for the given names, silently skip unknown ones."""
    return [_REGISTRY[name] for name in names if name in _REGISTRY]


def get_tool(name: str) -> Tool | None:
    return _REGISTRY.get(name)
