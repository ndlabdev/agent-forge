"""
Local MCP test server for AgentForge development.

Implements the MCP JSON-RPC protocol over Streamable HTTP transport.
Exposes real, functional tools: calculator, datetime, echo, UUID generator, word counter.

Usage:
    cd backend
    python ../scripts/mcp_test_server.py

Server runs at http://localhost:8765/mcp (Streamable HTTP)
"""

import json
import math
import uuid
from datetime import datetime, timezone

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

app = FastAPI(title="MCP Test Server", version="1.0.0")

# ── Tool definitions (MCP format) ──────────────────────────────

TOOLS = [
    {
        "name": "calculator",
        "description": "Evaluate a mathematical expression. Supports +, -, *, /, **, sqrt, abs, sin, cos, tan, log, pi, e.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "Math expression to evaluate, e.g. '2 + 3 * 4' or 'sqrt(16)'"
                }
            },
            "required": ["expression"]
        }
    },
    {
        "name": "current_datetime",
        "description": "Get the current date and time in a specified timezone offset or UTC.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "format": {
                    "type": "string",
                    "description": "Python strftime format string. Default: '%Y-%m-%d %H:%M:%S UTC'",
                    "default": "%Y-%m-%d %H:%M:%S UTC"
                }
            },
            "required": []
        }
    },
    {
        "name": "echo",
        "description": "Echo back the input message. Useful for testing MCP connectivity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message": {
                    "type": "string",
                    "description": "The message to echo back"
                }
            },
            "required": ["message"]
        }
    },
    {
        "name": "generate_uuid",
        "description": "Generate one or more random UUIDs (v4).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "count": {
                    "type": "integer",
                    "description": "Number of UUIDs to generate (1-10). Default: 1",
                    "default": 1,
                    "minimum": 1,
                    "maximum": 10
                }
            },
            "required": []
        }
    },
    {
        "name": "word_counter",
        "description": "Count words, characters, sentences, and lines in a text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": "The text to analyze"
                }
            },
            "required": ["text"]
        }
    },
    {
        "name": "json_formatter",
        "description": "Format, validate, or minify a JSON string.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "json_string": {
                    "type": "string",
                    "description": "The JSON string to process"
                },
                "action": {
                    "type": "string",
                    "enum": ["prettify", "minify", "validate"],
                    "description": "Action: prettify (indent), minify (compact), or validate (check syntax). Default: prettify",
                    "default": "prettify"
                }
            },
            "required": ["json_string"]
        }
    }
]

# ── Tool implementations ───────────────────────────────────────

_SAFE_MATH = {
    "abs": abs, "round": round, "min": min, "max": max,
    "sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "log": math.log, "log10": math.log10, "log2": math.log2,
    "ceil": math.ceil, "floor": math.floor,
    "pi": math.pi, "e": math.e,
    "pow": pow,
}


def _call_calculator(args: dict) -> str:
    expression = args.get("expression", "")
    try:
        result = eval(expression, {"__builtins__": {}}, _SAFE_MATH)  # noqa: S307
        return f"{expression} = {result}"
    except Exception as exc:
        return f"Error evaluating '{expression}': {exc}"


def _call_current_datetime(args: dict) -> str:
    fmt = args.get("format", "%Y-%m-%d %H:%M:%S UTC")
    now = datetime.now(timezone.utc)
    try:
        return now.strftime(fmt)
    except Exception:
        return now.isoformat()


def _call_echo(args: dict) -> str:
    return args.get("message", "(empty)")


def _call_generate_uuid(args: dict) -> str:
    count = min(max(int(args.get("count", 1)), 1), 10)
    uuids = [str(uuid.uuid4()) for _ in range(count)]
    return "\n".join(uuids)


def _call_word_counter(args: dict) -> str:
    text = args.get("text", "")
    words = len(text.split())
    chars = len(text)
    chars_no_spaces = len(text.replace(" ", ""))
    sentences = text.count(".") + text.count("!") + text.count("?")
    lines = text.count("\n") + (1 if text else 0)
    return json.dumps({
        "words": words,
        "characters": chars,
        "characters_no_spaces": chars_no_spaces,
        "sentences": sentences,
        "lines": lines
    }, indent=2)


def _call_json_formatter(args: dict) -> str:
    json_string = args.get("json_string", "")
    action = args.get("action", "prettify")
    try:
        parsed = json.loads(json_string)
        if action == "minify":
            return json.dumps(parsed, separators=(",", ":"))
        if action == "validate":
            return "Valid JSON"
        return json.dumps(parsed, indent=2)
    except json.JSONDecodeError as exc:
        if action == "validate":
            return f"Invalid JSON: {exc}"
        return f"Error: Invalid JSON - {exc}"


TOOL_HANDLERS = {
    "calculator": _call_calculator,
    "current_datetime": _call_current_datetime,
    "echo": _call_echo,
    "generate_uuid": _call_generate_uuid,
    "word_counter": _call_word_counter,
    "json_formatter": _call_json_formatter,
}

# ── MCP JSON-RPC protocol ─────────────────────────────────────

SERVER_INFO = {
    "name": "agentforge-test-server",
    "version": "1.0.0",
}

CAPABILITIES = {
    "tools": {"listChanged": False},
}


def _jsonrpc_response(req_id: str | int | None, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_error(req_id: str | int | None, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


@app.post("/mcp")
async def mcp_endpoint(request: Request):
    """Handle MCP JSON-RPC requests over Streamable HTTP."""
    body = await request.json()
    method = body.get("method", "")
    req_id = body.get("id")
    params = body.get("params", {})

    # Notifications (no id) — just acknowledge
    if req_id is None:
        return JSONResponse(content={}, status_code=202)

    if method == "initialize":
        return JSONResponse(content=_jsonrpc_response(req_id, {
            "protocolVersion": "2025-03-26",
            "capabilities": CAPABILITIES,
            "serverInfo": SERVER_INFO,
        }))

    if method == "tools/list":
        return JSONResponse(content=_jsonrpc_response(req_id, {"tools": TOOLS}))

    if method == "tools/call":
        tool_name = params.get("name", "")
        arguments = params.get("arguments", {})
        handler = TOOL_HANDLERS.get(tool_name)
        if not handler:
            return JSONResponse(content=_jsonrpc_response(req_id, {
                "content": [{"type": "text", "text": f"Unknown tool: {tool_name}"}],
                "isError": True,
            }))
        try:
            result_text = handler(arguments)
            return JSONResponse(content=_jsonrpc_response(req_id, {
                "content": [{"type": "text", "text": result_text}],
                "isError": False,
            }))
        except Exception as exc:
            return JSONResponse(content=_jsonrpc_response(req_id, {
                "content": [{"type": "text", "text": f"Tool error: {exc}"}],
                "isError": True,
            }))

    return JSONResponse(content=_jsonrpc_error(req_id, -32601, f"Method not found: {method}"))


@app.get("/health")
async def health():
    return {"status": "ok", "server": SERVER_INFO["name"]}


if __name__ == "__main__":
    print("=" * 60)
    print("  MCP Test Server — AgentForge Development")
    print("  Endpoint: http://localhost:8765/mcp")
    print("  Transport: Streamable HTTP")
    print(f"  Tools: {', '.join(t['name'] for t in TOOLS)}")
    print("=" * 60)
    uvicorn.run(app, host="0.0.0.0", port=8765)
