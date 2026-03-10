import asyncio
import json
import re
from typing import Any
from urllib.parse import urlparse

from app.tools.base import Tool

_MAX_QUERY_LENGTH = 5_000
_QUERY_TIMEOUT = 15  # seconds
_MAX_ROWS = 100

_ALLOWED_SCHEMES = {"postgresql", "postgres", "mysql", "sqlite"}

# Strict SQL write detection — strip comments first, then check keywords
_LINE_COMMENT = re.compile(r"--[^\n]*", re.MULTILINE)
_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)

_WRITE_KEYWORDS = frozenset({
    "INSERT", "UPDATE", "DELETE", "DROP", "CREATE", "ALTER",
    "TRUNCATE", "REPLACE", "GRANT", "REVOKE", "EXEC", "EXECUTE",
    "MERGE", "UPSERT", "PRAGMA", "ATTACH", "DETACH", "VACUUM",
    "REINDEX", "COPY", "LOAD", "CALL",
})


def _contains_write_operation(query: str) -> bool:
    """Check if query contains write operations after stripping comments."""
    cleaned = _LINE_COMMENT.sub(" ", query)
    cleaned = _BLOCK_COMMENT.sub(" ", cleaned)
    # Tokenize on word boundaries and check against blocklist
    tokens = re.findall(r"\b[A-Za-z_]+\b", cleaned)
    return any(t.upper() in _WRITE_KEYWORDS for t in tokens)


class DatabaseQueryTool(Tool):
    name = "database_query"
    description = (
        "Execute a read-only SQL query against a user-provided database. "
        "The connection string must be supplied as input. "
        "Only SELECT and read-only queries are allowed — "
        "INSERT, UPDATE, DELETE, DROP, and other write operations are blocked. "
        f"Returns up to {_MAX_ROWS} rows. Timeout: {_QUERY_TIMEOUT}s."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "connection_string": {
                "type": "string",
                "description": (
                    "Database connection URL "
                    "(e.g. postgresql://user:pass@host:5432/dbname, "
                    "mysql://user:pass@host:3306/dbname, "
                    "sqlite:///path/to/db.sqlite)"
                ),
            },
            "query": {
                "type": "string",
                "description": f"SQL query to execute (read-only, max {_MAX_QUERY_LENGTH} chars)",
            },
        },
        "required": ["connection_string", "query"],
    }

    async def _run(
        self,
        connection_string: str,
        query: str,
        **kwargs: Any,
    ) -> str:
        # Validate connection string scheme
        parsed = urlparse(connection_string)
        scheme = parsed.scheme.split("+")[0]  # handle postgresql+asyncpg etc.
        if scheme not in _ALLOWED_SCHEMES:
            return f"Error: unsupported database scheme '{scheme}'. Allowed: {', '.join(_ALLOWED_SCHEMES)}"

        if len(query) > _MAX_QUERY_LENGTH:
            return f"Error: query exceeds {_MAX_QUERY_LENGTH} character limit"

        # Block write operations (comment-aware)
        if _contains_write_operation(query):
            return "Error: write operations are not allowed. Only SELECT and read-only queries are permitted."

        # Block multiple statements (semicolons)
        cleaned = _LINE_COMMENT.sub(" ", query)
        cleaned = _BLOCK_COMMENT.sub(" ", cleaned)
        # Remove semicolons inside string literals naively is hard,
        # so just check for multiple statements by splitting
        statements = [s.strip() for s in cleaned.split(";") if s.strip()]
        if len(statements) > 1:
            return "Error: multiple statements are not allowed. Send one query at a time."

        try:
            result = await asyncio.wait_for(
                _execute_query(connection_string, query),
                timeout=_QUERY_TIMEOUT,
            )
        except TimeoutError:
            return f"Error: query timed out after {_QUERY_TIMEOUT}s"
        except Exception as exc:
            return f"Error: {exc!s}"[:500]

        rows, columns = result

        if not rows:
            return "Query returned 0 rows."

        truncated = len(rows) > _MAX_ROWS
        rows = rows[:_MAX_ROWS]

        lines = [f"Columns: {', '.join(columns)}", f"Rows returned: {len(rows)}{' (truncated)' if truncated else ''}", ""]

        # Format as table
        for row in rows:
            row_dict = dict(zip(columns, row))
            lines.append(json.dumps(row_dict, default=str, ensure_ascii=False))

        return "\n".join(lines)


async def _execute_query(
    connection_string: str, query: str
) -> tuple[list[tuple], list[str]]:
    """Execute a read-only SQL query using SQLAlchemy with NullPool."""
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    # Ensure async driver
    if connection_string.startswith("postgresql://"):
        connection_string = connection_string.replace(
            "postgresql://", "postgresql+asyncpg://", 1
        )
    elif connection_string.startswith("mysql://"):
        connection_string = connection_string.replace(
            "mysql://", "mysql+aiomysql://", 1
        )
    elif connection_string.startswith("sqlite://"):
        connection_string = connection_string.replace(
            "sqlite://", "sqlite+aiosqlite://", 1
        )

    # NullPool: no persistent connections — connection is closed immediately after use
    engine = create_async_engine(connection_string, poolclass=NullPool)

    try:
        async with engine.connect() as conn:
            result = await conn.execute(text(query))
            columns = list(result.keys())
            rows = result.fetchall()
            return rows, columns
    finally:
        await engine.dispose()
