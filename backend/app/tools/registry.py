from app.tools.base import Tool
from app.tools.calculator import CalculatorTool
from app.tools.code_execute import CodeExecuteTool
from app.tools.database_query import DatabaseQueryTool
from app.tools.email_send import EmailSendTool
from app.tools.file_create import FileCreateTool
from app.tools.github_tool import GitHubTool
from app.tools.google_sheets import GoogleSheetsTool
from app.tools.http_request import HttpRequestTool
from app.tools.image_generate import ImageGenerateTool
from app.tools.json_transform import JsonTransformTool
from app.tools.pdf_read import PdfReadTool
from app.tools.regex_tool import RegexTool
from app.tools.s3_upload import S3UploadTool
from app.tools.slack_notify import SlackNotifyTool
from app.tools.text_to_speech import TextToSpeechTool
from app.tools.web_scrape import WebScrapeTool
from app.tools.web_search import WebSearchTool

# Tool factories — fresh instance per run to avoid shared state (e.g. EmailSendTool._send_count)
_FACTORIES: dict[str, type[Tool]] = {
    "web_search": WebSearchTool,
    "web_scrape": WebScrapeTool,
    "http_request": HttpRequestTool,
    "email_send": EmailSendTool,
    "file_create": FileCreateTool,
    "calculator": CalculatorTool,
    "json_transform": JsonTransformTool,
    "regex_tool": RegexTool,
    "slack_notify": SlackNotifyTool,
    "code_execute": CodeExecuteTool,
    "database_query": DatabaseQueryTool,
    "pdf_read": PdfReadTool,
    "image_generate": ImageGenerateTool,
    "google_sheets": GoogleSheetsTool,
    "github": GitHubTool,
    "s3_upload": S3UploadTool,
    "text_to_speech": TextToSpeechTool,
}

ALL_TOOL_NAMES: list[str] = list(_FACTORIES.keys())


def get_tools(names: list[str]) -> list[Tool]:
    """Return fresh Tool instances for the given names, silently skip unknown ones."""
    return [_FACTORIES[name]() for name in names if name in _FACTORIES]


def get_tool(name: str) -> Tool | None:
    factory = _FACTORIES.get(name)
    return factory() if factory else None
