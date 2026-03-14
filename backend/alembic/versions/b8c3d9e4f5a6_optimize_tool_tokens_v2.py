"""Optimize tool descriptions and input_schemas for token efficiency v2.

Further reduces token count by removing self-explanatory field descriptions,
shortening tool descriptions, and removing redundant default annotations.

Revision ID: b8c3d9e4f5a6
Revises: a9c3d7e1f2b4
Create Date: 2026-03-14

"""
from alembic import op
import sqlalchemy as sa

revision = "b8c3d9e4f5a6"
down_revision = "a9c3d7e1f2b4"
branch_labels = None
depends_on = None

_UPDATES = {
    "web_search": {
        "description": "Search the web. Returns titles, URLs, and snippets.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "max_results": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 10,
                    "default": 5,
                },
            },
            "required": ["query"],
        },
    },
    "web_scrape": {
        "description": "Extract text from a web page. No JavaScript.",
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
            },
            "required": ["url"],
        },
    },
    "http_request": {
        "description": "HTTP request to an API. For web pages use web_scrape.",
        "input_schema": {
            "type": "object",
            "properties": {
                "method": {
                    "type": "string",
                    "enum": ["GET", "POST", "PUT", "PATCH", "DELETE"],
                },
                "url": {"type": "string"},
                "headers": {"type": "object"},
                "body": {"type": "object"},
                "params": {"type": "object"},
            },
            "required": ["method", "url"],
        },
    },
    "email_send": {
        "description": "Send email via Resend. Requires RESEND_API_KEY.",
        "input_schema": {
            "type": "object",
            "properties": {
                "to": {"type": "string", "format": "email"},
                "subject": {"type": "string", "maxLength": 200},
                "body": {"type": "string", "maxLength": 50000, "description": "Plain text or HTML"},
            },
            "required": ["to", "subject", "body"],
        },
    },
    "slack_notify": {
        "description": "Send Slack message via Incoming Webhook.",
        "input_schema": {
            "type": "object",
            "properties": {
                "webhook_url": {"type": "string"},
                "message": {"type": "string", "maxLength": 3000},
                "username": {"type": "string", "maxLength": 80, "description": "Bot name override"},
            },
            "required": ["webhook_url", "message"],
        },
    },
    "calculator": {
        "description": "Evaluate math. Supports +, -, *, /, //, %, **, abs, round, min, max.",
        "input_schema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string", "maxLength": 500},
            },
            "required": ["expression"],
        },
    },
    "json_transform": {
        "description": "Transform JSON: extract by path, filter arrays, list keys, or format.",
        "input_schema": {
            "type": "object",
            "properties": {
                "data": {"type": "string"},
                "operation": {
                    "type": "string",
                    "enum": ["extract", "filter", "keys", "pretty"],
                },
                "path": {"type": "string", "description": "Dot-path for extract"},
                "filter_key": {"type": "string"},
                "filter_value": {"type": "string"},
            },
            "required": ["data", "operation"],
        },
    },
    "regex_tool": {
        "description": "Apply regex to text. Python re syntax.",
        "input_schema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "maxLength": 1000},
                "text": {"type": "string"},
                "operation": {
                    "type": "string",
                    "enum": ["findall", "search", "match", "sub"],
                },
                "replacement": {"type": "string", "description": "For sub"},
                "flags": {
                    "type": "array",
                    "items": {"type": "string", "enum": ["IGNORECASE", "MULTILINE", "DOTALL"]},
                },
            },
            "required": ["pattern", "text", "operation"],
        },
    },
    "code_execute": {
        "description": "Run Python or JavaScript in a sandbox.",
        "input_schema": {
            "type": "object",
            "properties": {
                "language": {"type": "string", "enum": ["python", "javascript"]},
                "code": {"type": "string", "maxLength": 50000},
            },
            "required": ["language", "code"],
        },
    },
    "database_query": {
        "description": "Execute read-only SQL. Writes blocked.",
        "input_schema": {
            "type": "object",
            "properties": {
                "connection_string": {"type": "string", "description": "postgresql://, mysql://, sqlite:///"},
                "query": {"type": "string", "maxLength": 5000},
            },
            "required": ["connection_string", "query"],
        },
    },
    "file_create": {
        "description": "Create a text, markdown, or CSV file.",
        "input_schema": {
            "type": "object",
            "properties": {
                "filename": {"type": "string"},
                "content": {"type": "string"},
                "format": {"type": "string", "enum": ["text", "markdown", "csv"]},
            },
            "required": ["filename", "content", "format"],
        },
    },
    "pdf_read": {
        "description": "Download PDF from URL and extract text.",
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "pages": {"type": "string", "description": "e.g. '1-5' or '1,3,5'"},
            },
            "required": ["url"],
        },
    },
    "s3_upload": {
        "description": "Upload via S3 pre-signed PUT URL.",
        "input_schema": {
            "type": "object",
            "properties": {
                "presigned_url": {"type": "string"},
                "content": {"type": "string"},
                "content_type": {"type": "string", "description": "MIME type"},
                "filename": {"type": "string"},
            },
            "required": ["presigned_url", "content"],
        },
    },
    "github": {
        "description": "GitHub API: repos, issues, PRs, files, code search. Token needed for private repos.",
        "input_schema": {
            "type": "object",
            "properties": {
                "operation": {
                    "type": "string",
                    "enum": ["get_repo", "list_issues", "create_issue", "get_file", "search_code", "list_pulls", "create_comment"],
                },
                "owner": {"type": "string"},
                "repo": {"type": "string"},
                "token": {"type": "string"},
                "title": {"type": "string"},
                "body": {"type": "string"},
                "path": {"type": "string"},
                "query": {"type": "string"},
                "issue_number": {"type": "integer"},
                "state": {"type": "string", "enum": ["open", "closed", "all"]},
            },
            "required": ["operation", "owner", "repo"],
        },
    },
    "google_sheets": {
        "description": "Read or write Google Sheets. Requires service account key.",
        "input_schema": {
            "type": "object",
            "properties": {
                "operation": {"type": "string", "enum": ["read", "write"]},
                "spreadsheet_id": {"type": "string"},
                "range": {"type": "string", "description": "A1 notation"},
                "service_account_key": {"type": "string", "description": "JSON key string"},
                "values": {"type": "array", "description": "2D array for write", "items": {"type": "array", "items": {}}},
            },
            "required": ["operation", "spreadsheet_id", "range", "service_account_key"],
        },
    },
    "image_generate": {
        "description": "Generate image from text via DALL-E 3. Requires OPENAI_API_KEY.",
        "input_schema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "maxLength": 4000},
                "size": {"type": "string", "enum": ["1024x1024", "1792x1024", "1024x1792"]},
                "quality": {"type": "string", "enum": ["standard", "hd"]},
            },
            "required": ["prompt"],
        },
    },
    "text_to_speech": {
        "description": "Text to speech via OpenAI TTS. Returns base64 audio. Requires OPENAI_API_KEY.",
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "maxLength": 4096},
                "voice": {"type": "string", "enum": ["alloy", "echo", "fable", "onyx", "nova", "shimmer"]},
                "format": {"type": "string", "enum": ["mp3", "opus", "aac", "flac"]},
                "speed": {"type": "number", "minimum": 0.25, "maximum": 4.0},
            },
            "required": ["text"],
        },
    },
}


# Store previous values for downgrade
_PREVIOUS = {
    "web_search": {
        "description": "Search the web for current information. Returns titles, URLs, and snippets.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query"},
                "max_results": {"type": "integer", "minimum": 1, "maximum": 10, "default": 5, "description": "Number of results. Default: 5"},
            },
            "required": ["query"],
        },
    },
    "web_scrape": {
        "description": "Extract readable text from a web page. Does not execute JavaScript.",
        "input_schema": {"type": "object", "properties": {"url": {"type": "string", "description": "Page URL"}}, "required": ["url"]},
    },
    "http_request": {
        "description": "Make an HTTP request to an external API. For web pages, use web_scrape instead.",
        "input_schema": {
            "type": "object",
            "properties": {
                "method": {"type": "string", "enum": ["GET", "POST", "PUT", "PATCH", "DELETE"]},
                "url": {"type": "string", "description": "Full URL"},
                "headers": {"type": "object", "description": "Request headers"},
                "body": {"type": "object", "description": "JSON request body"},
                "params": {"type": "object", "description": "URL query parameters"},
            },
            "required": ["method", "url"],
        },
    },
    "email_send": {
        "description": "Send an email via Resend API. Requires RESEND_API_KEY.",
        "input_schema": {
            "type": "object",
            "properties": {
                "to": {"type": "string", "format": "email", "description": "Recipient email address"},
                "subject": {"type": "string", "maxLength": 200, "description": "Email subject line"},
                "body": {"type": "string", "maxLength": 50000, "description": "Email body, plain text or HTML"},
            },
            "required": ["to", "subject", "body"],
        },
    },
    "slack_notify": {
        "description": "Send a message to a Slack channel via Incoming Webhook.",
        "input_schema": {
            "type": "object",
            "properties": {
                "webhook_url": {"type": "string", "description": "Slack Incoming Webhook URL"},
                "message": {"type": "string", "maxLength": 3000, "description": "Message text (mrkdwn supported)"},
                "username": {"type": "string", "maxLength": 80, "description": "Display name override"},
            },
            "required": ["webhook_url", "message"],
        },
    },
    "calculator": {
        "description": "Evaluate a math expression. Supports +, -, *, /, //, %, ** and abs, round, min, max, int, float.",
        "input_schema": {"type": "object", "properties": {"expression": {"type": "string", "maxLength": 500, "description": "Math expression to evaluate"}}, "required": ["expression"]},
    },
    "json_transform": {
        "description": "Parse and transform JSON data. Extract values by dot-path, filter arrays, list keys, or pretty-print.",
        "input_schema": {
            "type": "object",
            "properties": {
                "data": {"type": "string", "description": "JSON string to process"},
                "operation": {"type": "string", "enum": ["extract", "filter", "keys", "pretty"], "description": "extract: get value by path, filter: match array items, keys: list keys, pretty: format"},
                "path": {"type": "string", "description": "Dot-notation path (extract)"},
                "filter_key": {"type": "string", "description": "Field name to match (filter)"},
                "filter_value": {"type": "string", "description": "Value to match (filter)"},
            },
            "required": ["data", "operation"],
        },
    },
    "regex_tool": {
        "description": "Apply a regular expression pattern to text. Python re syntax.",
        "input_schema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "maxLength": 1000, "description": "Regex pattern"},
                "text": {"type": "string", "description": "Text to search"},
                "operation": {"type": "string", "enum": ["findall", "search", "match", "sub"], "description": "findall: all matches, search: first match, match: from start, sub: replace"},
                "replacement": {"type": "string", "description": "Replacement string for sub (supports \\1 backreferences)"},
                "flags": {"type": "array", "items": {"type": "string", "enum": ["IGNORECASE", "MULTILINE", "DOTALL"]}},
            },
            "required": ["pattern", "text", "operation"],
        },
    },
    "code_execute": {
        "description": "Execute Python or JavaScript code in a sandboxed environment. Use for calculations, data processing, or generating outputs.",
        "input_schema": {
            "type": "object",
            "properties": {
                "language": {"type": "string", "enum": ["python", "javascript"], "description": "Programming language"},
                "code": {"type": "string", "maxLength": 50000, "description": "Source code to execute"},
            },
            "required": ["language", "code"],
        },
    },
    "database_query": {
        "description": "Execute a read-only SQL query. Write operations are blocked.",
        "input_schema": {
            "type": "object",
            "properties": {
                "connection_string": {"type": "string", "description": "Database URL (postgresql://, mysql://, sqlite:///)"},
                "query": {"type": "string", "maxLength": 5000, "description": "Read-only SQL query"},
            },
            "required": ["connection_string", "query"],
        },
    },
    "file_create": {
        "description": "Create a text, markdown, or CSV file and return its content.",
        "input_schema": {
            "type": "object",
            "properties": {
                "filename": {"type": "string", "description": "File name with extension"},
                "content": {"type": "string", "description": "File content"},
                "format": {"type": "string", "enum": ["text", "markdown", "csv"], "description": "File format"},
            },
            "required": ["filename", "content", "format"],
        },
    },
    "pdf_read": {
        "description": "Download a PDF from a URL and extract its text content.",
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "URL of the PDF file"},
                "pages": {"type": "string", "description": "Page range to extract, e.g. '1-5' or '1,3,5'. Default: all"},
            },
            "required": ["url"],
        },
    },
    "s3_upload": {
        "description": "Upload content to S3-compatible storage using a pre-signed PUT URL.",
        "input_schema": {
            "type": "object",
            "properties": {
                "presigned_url": {"type": "string", "description": "Pre-signed PUT URL"},
                "content": {"type": "string", "description": "Content to upload"},
                "content_type": {"type": "string", "description": "MIME type. Default: text/plain"},
                "filename": {"type": "string", "description": "Original filename for reference"},
            },
            "required": ["presigned_url", "content"],
        },
    },
    "github": {
        "description": "Interact with GitHub repositories. Requires a personal access token for private repos or write operations.",
        "input_schema": {
            "type": "object",
            "properties": {
                "operation": {"type": "string", "enum": ["get_repo", "list_issues", "create_issue", "get_file", "search_code", "list_pulls", "create_comment"]},
                "owner": {"type": "string", "description": "Repository owner"},
                "repo": {"type": "string", "description": "Repository name"},
                "token": {"type": "string", "description": "GitHub personal access token"},
                "title": {"type": "string", "description": "Issue title (create_issue)"},
                "body": {"type": "string", "description": "Body text in markdown (create_issue, create_comment)"},
                "path": {"type": "string", "description": "File path (get_file)"},
                "query": {"type": "string", "description": "Search query (search_code)"},
                "issue_number": {"type": "integer", "description": "Issue/PR number (create_comment)"},
                "state": {"type": "string", "enum": ["open", "closed", "all"], "description": "State filter. Default: open"},
            },
            "required": ["operation", "owner", "repo"],
        },
    },
    "google_sheets": {
        "description": "Read from or write to a Google Spreadsheet. Requires a service account JSON key and the spreadsheet ID.",
        "input_schema": {
            "type": "object",
            "properties": {
                "operation": {"type": "string", "enum": ["read", "write"]},
                "spreadsheet_id": {"type": "string", "description": "Spreadsheet ID from the URL"},
                "range": {"type": "string", "description": "Cell range in A1 notation"},
                "service_account_key": {"type": "string", "description": "Service account JSON key as string"},
                "values": {"type": "array", "description": "2D array for write operation", "items": {"type": "array", "items": {}}},
            },
            "required": ["operation", "spreadsheet_id", "range", "service_account_key"],
        },
    },
    "image_generate": {
        "description": "Generate an image from a text prompt using DALL-E 3. Requires OPENAI_API_KEY.",
        "input_schema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "maxLength": 4000, "description": "Image description"},
                "size": {"type": "string", "enum": ["1024x1024", "1792x1024", "1024x1792"], "description": "Default: 1024x1024"},
                "quality": {"type": "string", "enum": ["standard", "hd"], "description": "Default: standard"},
            },
            "required": ["prompt"],
        },
    },
    "text_to_speech": {
        "description": "Convert text to speech audio. Returns base64-encoded audio. Requires OPENAI_API_KEY.",
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "maxLength": 4096, "description": "Text to convert"},
                "voice": {"type": "string", "enum": ["alloy", "echo", "fable", "onyx", "nova", "shimmer"], "description": "Default: alloy"},
                "format": {"type": "string", "enum": ["mp3", "opus", "aac", "flac"], "description": "Default: mp3"},
                "speed": {"type": "number", "minimum": 0.25, "maximum": 4.0, "description": "Speed multiplier. Default: 1.0"},
            },
            "required": ["text"],
        },
    },
}


def upgrade() -> None:
    conn = op.get_bind()
    tools_table = sa.table(
        "tools",
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("input_schema", sa.JSON),
    )

    for name, data in _UPDATES.items():
        conn.execute(
            tools_table.update()
            .where(tools_table.c.name == name)
            .values(
                description=data["description"],
                input_schema=data["input_schema"],
            )
        )


def downgrade() -> None:
    conn = op.get_bind()
    tools_table = sa.table(
        "tools",
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("input_schema", sa.JSON),
    )

    for name, data in _PREVIOUS.items():
        conn.execute(
            tools_table.update()
            .where(tools_table.c.name == name)
            .values(
                description=data["description"],
                input_schema=data["input_schema"],
            )
        )
