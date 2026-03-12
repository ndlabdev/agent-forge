"""Create tools table with seed data.

Revision ID: x6y0z4a8b9c1
Revises: w5x9y3z6a7b8
Create Date: 2026-03-12

"""
import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "x6y0z4a8b9c1"
down_revision = "w5x9y3z6a7b8"
branch_labels = None
depends_on = None

# Seed data for all 17 built-in tools
_TOOLS = [
    # ── Web ──────────────────────────────────────────────────
    {
        "name": "web_search",
        "display_name": "Web Search",
        "description": (
            "Search the web for current information using DuckDuckGo. "
            "Returns titles, URLs, and snippets. "
            "Use when you need to find information but don't have a specific URL."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "The search query"},
                "max_results": {
                    "type": "integer",
                    "description": "Number of results to return (1-10). Default: 5.",
                    "default": 5,
                },
            },
            "required": ["query"],
        },
        "category": "web",
        "sort_order": 1,
    },
    {
        "name": "web_scrape",
        "display_name": "Web Scrape",
        "description": (
            "Extract readable text from a web page URL. "
            "Use when you have a specific URL and need its content. "
            "Does not execute JavaScript."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "The full URL to scrape (must start with http:// or https://)",
                },
            },
            "required": ["url"],
        },
        "category": "web",
        "sort_order": 2,
    },
    {
        "name": "http_request",
        "display_name": "HTTP Request",
        "description": (
            "Make an HTTP request to an external API. "
            "Use for REST API calls, not for reading web pages (use web_scrape instead). "
            "Returns status code, headers, and body."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "method": {
                    "type": "string",
                    "description": "HTTP method: GET, POST, PUT, PATCH, or DELETE",
                    "enum": ["GET", "POST", "PUT", "PATCH", "DELETE"],
                },
                "url": {"type": "string", "description": "Full URL (must be http or https)"},
                "headers": {"type": "object", "description": "Optional request headers as key-value pairs"},
                "body": {"type": "object", "description": "Optional JSON request body (for POST, PUT, PATCH)"},
                "params": {"type": "object", "description": "Optional URL query parameters as key-value pairs"},
            },
            "required": ["method", "url"],
        },
        "category": "web",
        "sort_order": 3,
    },
    # ── Communication ────────────────────────────────────────
    {
        "name": "email_send",
        "display_name": "Email Send",
        "description": "Send an email via Resend API. Requires RESEND_API_KEY.",
        "input_schema": {
            "type": "object",
            "properties": {
                "to": {"type": "string", "description": "Recipient email address"},
                "subject": {"type": "string", "description": "Email subject line (max 200 chars)"},
                "body": {"type": "string", "description": "Email body — plain text or HTML (max 50KB)"},
            },
            "required": ["to", "subject", "body"],
        },
        "category": "communication",
        "sort_order": 1,
    },
    {
        "name": "slack_notify",
        "display_name": "Slack Notify",
        "description": (
            "Send a message to a Slack channel via an Incoming Webhook URL. "
            "Use to notify teams of results, alerts, or completed tasks. "
            "Supports Slack mrkdwn formatting."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "webhook_url": {
                    "type": "string",
                    "description": "Slack Incoming Webhook URL (https://hooks.slack.com/services/...)",
                },
                "message": {
                    "type": "string",
                    "maxLength": 3000,
                    "description": "Message text to send. Supports Slack mrkdwn formatting.",
                },
                "username": {
                    "type": "string",
                    "description": "Optional display name override for the bot (max 80 chars)",
                },
            },
            "required": ["webhook_url", "message"],
        },
        "category": "communication",
        "sort_order": 2,
    },
    # ── Data Processing ──────────────────────────────────────
    {
        "name": "calculator",
        "display_name": "Calculator",
        "description": (
            "Evaluate a mathematical expression safely. "
            "Supports arithmetic (+, -, *, /, //, %, **), parentheses, and functions: "
            "abs(), round(), min(), max(), int(), float()."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "Mathematical expression to evaluate, e.g. '(1500 * 1.08) / 12'",
                },
            },
            "required": ["expression"],
        },
        "category": "data",
        "sort_order": 1,
    },
    {
        "name": "json_transform",
        "display_name": "JSON Transform",
        "description": (
            "Parse and transform JSON data. Supports extracting values by dot-notation path, "
            "filtering arrays by field value, listing top-level keys, or pretty-printing."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "data": {"type": "string", "description": "JSON string to process"},
                "operation": {
                    "type": "string",
                    "enum": ["extract", "filter", "keys", "pretty"],
                    "description": "'extract' gets a value by dot-path, 'filter' selects array items, 'keys' lists top-level keys, 'pretty' formats JSON",
                },
                "path": {"type": "string", "description": "For 'extract': dot-notation path like 'user.address.city'"},
                "filter_key": {"type": "string", "description": "For 'filter': the field name to match on"},
                "filter_value": {"type": "string", "description": "For 'filter': the value to match"},
            },
            "required": ["data", "operation"],
        },
        "category": "data",
        "sort_order": 2,
    },
    {
        "name": "regex_tool",
        "display_name": "Regex Tool",
        "description": (
            "Test a regular expression pattern against text. "
            "Supports findall, search, match, and sub operations. Uses Python regex syntax."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Regular expression pattern (Python re syntax)"},
                "text": {"type": "string", "description": "Text to apply the pattern to"},
                "operation": {
                    "type": "string",
                    "enum": ["findall", "search", "match", "sub"],
                    "description": "'findall' returns all matches, 'search' finds first match, 'match' checks from start, 'sub' replaces",
                },
                "replacement": {"type": "string", "description": "For 'sub': the replacement string"},
                "flags": {
                    "type": "array",
                    "items": {"type": "string", "enum": ["IGNORECASE", "MULTILINE", "DOTALL"]},
                    "description": "Optional regex flags",
                },
            },
            "required": ["pattern", "text", "operation"],
        },
        "category": "data",
        "sort_order": 3,
    },
    # ── Development ──────────────────────────────────────────
    {
        "name": "code_execute",
        "display_name": "Code Execute",
        "description": (
            "Execute Python or JavaScript code in a sandboxed subprocess. "
            "No network access, limited resources. Timeout: 15s. Max code size: 50KB."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "language": {
                    "type": "string",
                    "enum": ["python", "javascript"],
                    "description": "Programming language: python or javascript",
                },
                "code": {"type": "string", "description": "Source code to execute"},
            },
            "required": ["language", "code"],
        },
        "category": "code",
        "sort_order": 1,
    },
    {
        "name": "database_query",
        "display_name": "Database Query",
        "description": (
            "Execute a read-only SQL query against a user-provided database. "
            "Write operations (INSERT, UPDATE, DELETE, DROP) are blocked."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "connection_string": {
                    "type": "string",
                    "description": "Database connection URL (postgresql://, mysql://, sqlite:///)",
                },
                "query": {
                    "type": "string",
                    "maxLength": 5000,
                    "description": "SQL query to execute (read-only)",
                },
            },
            "required": ["connection_string", "query"],
        },
        "category": "code",
        "sort_order": 2,
    },
    # ── File Management ──────────────────────────────────────
    {
        "name": "file_create",
        "display_name": "File Create",
        "description": (
            "Create a text, markdown, or CSV file. "
            "Returns the file content so it can be included in the run result."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "filename": {"type": "string", "description": "File name (e.g. 'report.md', 'data.csv')"},
                "content": {"type": "string", "description": "File content"},
                "format": {
                    "type": "string",
                    "enum": ["text", "markdown", "csv"],
                    "description": "File format: text, markdown, or csv",
                },
            },
            "required": ["filename", "content", "format"],
        },
        "category": "file",
        "sort_order": 1,
    },
    {
        "name": "pdf_read",
        "display_name": "PDF Read",
        "description": (
            "Download a PDF from a URL and extract its text content. "
            "Supports up to 10MB PDF files and 50 pages."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "URL of the PDF file to read (must be http or https)"},
                "pages": {
                    "type": "string",
                    "description": "Optional page range to extract (e.g. '1-5', '1,3,5'). Defaults to all pages.",
                },
            },
            "required": ["url"],
        },
        "category": "file",
        "sort_order": 2,
    },
    {
        "name": "s3_upload",
        "display_name": "S3 Upload",
        "description": (
            "Upload content to S3-compatible storage using a pre-signed PUT URL. "
            "Supports AWS S3, Cloudflare R2, GCS, DigitalOcean Spaces, Azure Blob."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "presigned_url": {"type": "string", "description": "Pre-signed S3 PUT URL for uploading"},
                "content": {"type": "string", "description": "Content to upload (text)"},
                "content_type": {
                    "type": "string",
                    "description": "MIME type (e.g. 'text/plain', 'application/json'). Default: text/plain",
                },
                "filename": {"type": "string", "description": "Original filename for reference (optional)"},
            },
            "required": ["presigned_url", "content"],
        },
        "category": "file",
        "sort_order": 3,
    },
    # ── Integration ──────────────────────────────────────────
    {
        "name": "github",
        "display_name": "GitHub",
        "description": (
            "Interact with GitHub repositories — read files, list issues, create issues, "
            "search code, and get repo info. Requires a GitHub personal access token for "
            "private repos or write operations. Max 15 operations per run."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "operation": {
                    "type": "string",
                    "enum": ["get_repo", "list_issues", "create_issue", "get_file", "search_code", "list_pulls", "create_comment"],
                    "description": "The GitHub operation to perform",
                },
                "owner": {"type": "string", "description": "Repository owner (user or org)"},
                "repo": {"type": "string", "description": "Repository name"},
                "token": {"type": "string", "description": "GitHub personal access token"},
                "title": {"type": "string", "description": "For create_issue: issue title"},
                "body": {"type": "string", "description": "For create_issue/create_comment: body text"},
                "path": {"type": "string", "description": "For get_file: file path in the repository"},
                "query": {"type": "string", "description": "For search_code: search query"},
                "issue_number": {"type": "integer", "description": "For create_comment: issue or PR number"},
                "state": {
                    "type": "string",
                    "enum": ["open", "closed", "all"],
                    "description": "For list_issues/list_pulls: filter by state (default: open)",
                },
            },
            "required": ["operation", "owner", "repo"],
        },
        "category": "integration",
        "sort_order": 1,
    },
    {
        "name": "google_sheets",
        "display_name": "Google Sheets",
        "description": (
            "Read from or write to a Google Spreadsheet. "
            "Requires a Google service account JSON key. "
            "Read returns up to 500 rows. Write limited to 100 rows per call."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "operation": {
                    "type": "string",
                    "enum": ["read", "write"],
                    "description": "Operation to perform: read or write",
                },
                "spreadsheet_id": {"type": "string", "description": "Google Spreadsheet ID (from the URL)"},
                "range": {"type": "string", "description": "Cell range in A1 notation (e.g. 'Sheet1!A1:D10')"},
                "service_account_key": {"type": "string", "description": "Google service account JSON key as a string"},
                "values": {
                    "type": "array",
                    "description": "For write: 2D array of values",
                    "items": {"type": "array", "items": {}},
                },
            },
            "required": ["operation", "spreadsheet_id", "range", "service_account_key"],
        },
        "category": "integration",
        "sort_order": 2,
    },
    # ── Media ────────────────────────────────────────────────
    {
        "name": "image_generate",
        "display_name": "Image Generate",
        "description": (
            "Generate an image from a text prompt using DALL-E 3. "
            "Returns a URL to the generated image. Requires OPENAI_API_KEY."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "prompt": {
                    "type": "string",
                    "maxLength": 4000,
                    "description": "Text description of the image to generate",
                },
                "size": {
                    "type": "string",
                    "enum": ["1024x1024", "1792x1024", "1024x1792"],
                    "description": "Image size. Default: 1024x1024",
                },
                "quality": {
                    "type": "string",
                    "enum": ["standard", "hd"],
                    "description": "Image quality. Default: standard",
                },
            },
            "required": ["prompt"],
        },
        "category": "media",
        "sort_order": 1,
    },
    {
        "name": "text_to_speech",
        "display_name": "Text to Speech",
        "description": (
            "Convert text to speech audio using OpenAI's TTS API. "
            "Returns base64-encoded audio. Requires OPENAI_API_KEY."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "maxLength": 4096,
                    "description": "Text to convert to speech",
                },
                "voice": {
                    "type": "string",
                    "enum": ["alloy", "echo", "fable", "onyx", "nova", "shimmer"],
                    "description": "Voice to use. Default: alloy",
                },
                "format": {
                    "type": "string",
                    "enum": ["mp3", "opus", "aac", "flac"],
                    "description": "Audio format. Default: mp3",
                },
                "speed": {
                    "type": "number",
                    "minimum": 0.25,
                    "maximum": 4.0,
                    "description": "Speech speed multiplier. Default: 1.0",
                },
            },
            "required": ["text"],
        },
        "category": "media",
        "sort_order": 2,
    },
]


def upgrade() -> None:
    # Create tools table
    op.create_table(
        "tools",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("name", sa.String(50), unique=True, nullable=False),
        sa.Column("display_name", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("input_schema", JSONB(), nullable=False, server_default="{}"),
        sa.Column("category", sa.String(50), nullable=False, server_default="general"),
        sa.Column("is_active", sa.Boolean(), server_default="true"),
        sa.Column("config", JSONB(), server_default="{}"),
        sa.Column("sort_order", sa.Integer(), server_default="0"),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )

    # Partial index for active tools by category
    op.create_index(
        "idx_tools_active_category",
        "tools",
        ["category", "sort_order"],
        postgresql_where=sa.text("is_active = true"),
    )

    # Seed data
    tools_table = sa.table(
        "tools",
        sa.column("id", sa.String),
        sa.column("name", sa.String),
        sa.column("display_name", sa.String),
        sa.column("description", sa.Text),
        sa.column("input_schema", JSONB),
        sa.column("category", sa.String),
        sa.column("sort_order", sa.Integer),
    )

    op.bulk_insert(
        tools_table,
        [
            {
                "id": str(uuid.uuid4()),
                "name": t["name"],
                "display_name": t["display_name"],
                "description": t["description"],
                "input_schema": t["input_schema"],
                "category": t["category"],
                "sort_order": t["sort_order"],
            }
            for t in _TOOLS
        ],
    )


def downgrade() -> None:
    op.drop_index("idx_tools_active_category", table_name="tools")
    op.drop_table("tools")
