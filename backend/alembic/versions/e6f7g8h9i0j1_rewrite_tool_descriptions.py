"""Rewrite tool descriptions for agent clarity and token efficiency.

Remove implementation details (API provider names, API key requirements,
internal protocols) that waste tokens and leak backend details.
Descriptions should tell the AI agent WHAT the tool does and WHEN to use it.

Revision ID: e6f7g8h9i0j1
Revises: d5e6f7g8h9i0
Create Date: 2026-03-15

"""
from alembic import op
import sqlalchemy as sa

revision = "e6f7g8h9i0j1"
down_revision = "d5e6f7g8h9i0"
branch_labels = None
depends_on = None

_UPDATES = {
    "web_search": "Search the web. Returns titles, URLs, and snippets.",
    "web_scrape": "Extract readable text from a web page. Does not run JavaScript.",
    "http_request": "Make an HTTP request to an API endpoint. For web pages, use web_scrape instead.",
    "email_send": "Send an email to a recipient with a subject and body (plain text or HTML).",
    "slack_notify": "Send a message to a Slack channel.",
    "calculator": "Evaluate a math expression. Supports +, -, *, /, //, %, **, abs, round, min, max.",
    "json_transform": "Transform JSON: extract value by dot-path, filter arrays, list keys, or pretty-print.",
    "regex_tool": "Apply a regex pattern to text. Supports findall, search, match, and substitution.",
    "code_execute": "Run Python or JavaScript code in a sandbox. Use for calculations or data processing.",
    "database_query": "Execute a read-only SQL query against a database. Write operations are blocked.",
    "file_create": "Create a downloadable text, markdown, or CSV file.",
    "pdf_read": "Extract text content from a PDF at a given URL.",
    "s3_upload": "Upload content to cloud storage using a pre-signed URL.",
    "github": "Interact with GitHub: browse repos, manage issues/PRs, read files, and search code.",
    "google_sheets": "Read from or write to a Google Spreadsheet.",
    "image_generate": "Generate an image from a text description.",
    "text_to_speech": "Convert text to speech audio.",
}

# Store previous values for downgrade
_PREVIOUS = {
    "web_search": "Search the web. Returns titles, URLs, and snippets.",
    "web_scrape": "Extract text from a web page. No JavaScript.",
    "http_request": "HTTP request to an API. For web pages use web_scrape.",
    "email_send": "Send email via Resend. Requires RESEND_API_KEY.",
    "slack_notify": "Send Slack message via Incoming Webhook.",
    "calculator": "Evaluate math. Supports +, -, *, /, //, %, **, abs, round, min, max.",
    "json_transform": "Transform JSON: extract by path, filter arrays, list keys, or format.",
    "regex_tool": "Apply regex to text. Python re syntax.",
    "code_execute": "Run Python or JavaScript in a sandbox.",
    "database_query": "Execute read-only SQL. Writes blocked.",
    "file_create": "Create a text, markdown, or CSV file.",
    "pdf_read": "Download PDF from URL and extract text.",
    "s3_upload": "Upload via S3 pre-signed PUT URL.",
    "github": "GitHub API: repos, issues, PRs, files, code search. Token needed for private repos.",
    "google_sheets": "Read or write Google Sheets. Requires service account key.",
    "image_generate": "Generate image from text via DALL-E 3. Requires OPENAI_API_KEY.",
    "text_to_speech": "Text to speech via OpenAI TTS. Returns base64 audio. Requires OPENAI_API_KEY.",
}


def upgrade() -> None:
    conn = op.get_bind()
    tools_table = sa.table(
        "tools",
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
    )

    for name, description in _UPDATES.items():
        conn.execute(
            tools_table.update()
            .where(tools_table.c.name == name)
            .values(description=description)
        )


def downgrade() -> None:
    conn = op.get_bind()
    tools_table = sa.table(
        "tools",
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
    )

    for name, description in _PREVIOUS.items():
        conn.execute(
            tools_table.update()
            .where(tools_table.c.name == name)
            .values(description=description)
        )
