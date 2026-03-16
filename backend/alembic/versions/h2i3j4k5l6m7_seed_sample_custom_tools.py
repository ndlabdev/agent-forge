"""Seed sample custom tools for demo/testing

Revision ID: h2i3j4k5l6m7
Revises: g1h2i3j4k5l6
Create Date: 2026-03-16

"""
import json

from alembic import op
import sqlalchemy as sa

revision: str = "h2i3j4k5l6m7"
down_revision: str = "g1h2i3j4k5l6"
branch_labels = None
depends_on = None

_SAMPLES = [
    {
        "name": "weather_lookup",
        "display_name": "Weather Lookup",
        "description": "Get current weather conditions for any city using the Open-Meteo API. Returns temperature, humidity, wind speed, and weather description. No API key required.",
        "input_schema": json.dumps({
            "type": "object",
            "properties": {
                "latitude": {
                    "type": "string",
                    "description": "Latitude of the location (e.g. 21.03 for Hanoi)"
                },
                "longitude": {
                    "type": "string",
                    "description": "Longitude of the location (e.g. 105.85 for Hanoi)"
                }
            },
            "required": ["latitude", "longitude"]
        }),
        "http_method": "GET",
        "url_template": "https://api.open-meteo.com/v1/forecast?latitude={{latitude}}&longitude={{longitude}}&current=temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code",
        "headers_template": json.dumps({}),
        "body_template": None,
        "query_params_template": None,
        "auth_type": None,
        "auth_config": None,
        "timeout_seconds": 10,
        "test_payload": json.dumps({"latitude": "21.03", "longitude": "105.85"}),
    },
    {
        "name": "jsonplaceholder_posts",
        "display_name": "JSONPlaceholder Posts",
        "description": "Fetch or create posts from the JSONPlaceholder fake REST API. Useful for testing HTTP integrations. Supports GET (list/detail) and POST (create).",
        "input_schema": json.dumps({
            "type": "object",
            "properties": {
                "post_id": {
                    "type": "string",
                    "description": "Post ID to fetch (leave empty to list all posts)"
                }
            },
            "required": []
        }),
        "http_method": "GET",
        "url_template": "https://jsonplaceholder.typicode.com/posts/{{post_id}}",
        "headers_template": json.dumps({"Accept": "application/json"}),
        "body_template": None,
        "query_params_template": None,
        "auth_type": None,
        "auth_config": None,
        "timeout_seconds": 10,
        "test_payload": json.dumps({"post_id": "1"}),
    },
    {
        "name": "ip_geolocation",
        "display_name": "IP Geolocation",
        "description": "Look up geographic location, ISP, and timezone information for any IP address using the free ip-api.com service.",
        "input_schema": json.dumps({
            "type": "object",
            "properties": {
                "ip_address": {
                    "type": "string",
                    "description": "IP address to look up (e.g. 8.8.8.8)"
                }
            },
            "required": ["ip_address"]
        }),
        "http_method": "GET",
        "url_template": "http://ip-api.com/json/{{ip_address}}?fields=status,message,country,regionName,city,zip,lat,lon,timezone,isp,org,query",
        "headers_template": json.dumps({}),
        "body_template": None,
        "query_params_template": None,
        "auth_type": None,
        "auth_config": None,
        "timeout_seconds": 10,
        "test_payload": json.dumps({"ip_address": "8.8.8.8"}),
    },
    {
        "name": "exchange_rates",
        "display_name": "Currency Exchange Rates",
        "description": "Get latest currency exchange rates relative to a base currency. Uses the free exchangerate.host API. Returns conversion rates for all major currencies.",
        "input_schema": json.dumps({
            "type": "object",
            "properties": {
                "base_currency": {
                    "type": "string",
                    "description": "Base currency code (e.g. USD, EUR, VND)"
                },
                "target_currency": {
                    "type": "string",
                    "description": "Target currency code to convert to (e.g. VND, JPY)"
                }
            },
            "required": ["base_currency", "target_currency"]
        }),
        "http_method": "GET",
        "url_template": "https://open.er-api.com/v6/latest/{{base_currency}}",
        "headers_template": json.dumps({}),
        "body_template": None,
        "query_params_template": None,
        "auth_type": None,
        "auth_config": None,
        "timeout_seconds": 10,
        "test_payload": json.dumps({"base_currency": "USD", "target_currency": "VND"}),
    },
    {
        "name": "create_pastebin",
        "display_name": "Create Text Paste",
        "description": "Create a temporary text paste on dpaste.org. Returns a URL to the created paste. Useful for sharing code snippets, logs, or text output.",
        "input_schema": json.dumps({
            "type": "object",
            "properties": {
                "content": {
                    "type": "string",
                    "description": "Text content to paste"
                },
                "title": {
                    "type": "string",
                    "description": "Title for the paste (optional)"
                },
                "syntax": {
                    "type": "string",
                    "description": "Syntax highlighting (e.g. python, json, text). Defaults to text."
                }
            },
            "required": ["content"]
        }),
        "http_method": "POST",
        "url_template": "https://dpaste.org/api/",
        "headers_template": json.dumps({"Content-Type": "application/x-www-form-urlencoded"}),
        "body_template": json.dumps({
            "content": "{{content}}",
            "title": "{{title}}",
            "syntax": "{{syntax}}",
            "expiry_days": "7"
        }),
        "query_params_template": None,
        "auth_type": None,
        "auth_config": None,
        "timeout_seconds": 15,
        "test_payload": json.dumps({"content": "Hello from AgentForge!", "title": "Test Paste", "syntax": "text"}),
    },
]


def upgrade() -> None:
    conn = op.get_bind()

    # Get target user (prefer longdang0412, fallback to first user)
    first_user = conn.execute(
        sa.text("SELECT id FROM users WHERE email = 'longdang0412@gmail.com' LIMIT 1")
    ).scalar()
    if not first_user:
        first_user = conn.execute(
            sa.text("SELECT id FROM users ORDER BY created_at ASC LIMIT 1")
        ).scalar()

    if not first_user:
        return  # No users yet, skip seeding

    for tool in _SAMPLES:
        conn.execute(
            sa.text(
                "INSERT INTO custom_tools "
                "(id, user_id, name, display_name, description, input_schema, "
                "http_method, url_template, headers_template, body_template, "
                "query_params_template, auth_type, auth_config, timeout_seconds, "
                "test_payload, is_active) "
                "VALUES ("
                "gen_random_uuid()::text, :user_id, :name, :display_name, :description, "
                "CAST(:input_schema AS jsonb), :http_method, :url_template, CAST(:headers_template AS jsonb), "
                "CAST(:body_template AS jsonb), CAST(:query_params_template AS jsonb), :auth_type, "
                "CAST(:auth_config AS jsonb), :timeout_seconds, CAST(:test_payload AS jsonb), true"
                ") ON CONFLICT (user_id, name) DO NOTHING"
            ),
            {
                "user_id": first_user,
                "name": tool["name"],
                "display_name": tool["display_name"],
                "description": tool["description"],
                "input_schema": tool["input_schema"],
                "http_method": tool["http_method"],
                "url_template": tool["url_template"],
                "headers_template": tool["headers_template"],
                "body_template": tool["body_template"],
                "query_params_template": tool["query_params_template"],
                "auth_type": tool["auth_type"],
                "auth_config": tool["auth_config"],
                "timeout_seconds": tool["timeout_seconds"],
                "test_payload": tool["test_payload"],
            },
        )


def downgrade() -> None:
    conn = op.get_bind()
    names = [t["name"] for t in _SAMPLES]
    placeholders = ", ".join(f"'{n}'" for n in names)
    conn.execute(sa.text(f"DELETE FROM custom_tools WHERE name IN ({placeholders})"))
