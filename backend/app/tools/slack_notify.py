import re
from typing import Any

import httpx

from app.tools._ssrf import check_ssrf
from app.tools.base import Tool

_SLACK_WEBHOOK_RE = re.compile(r"^https://hooks\.slack\.com/services/[A-Za-z0-9/]+$")
_MAX_MESSAGES_PER_RUN = 10
_MAX_MESSAGE_LEN = 3_000
_REQUEST_TIMEOUT = 15


class SlackNotifyTool(Tool):
    name = "slack_notify"
    description = (
        "Send a message to a Slack channel via an Incoming Webhook URL. "
        "Use to notify teams of results, alerts, or completed tasks. "
        "The webhook URL must be a valid Slack Incoming Webhook "
        "(from https://api.slack.com/apps). Supports Slack mrkdwn formatting: "
        "*bold*, _italic_, `code`, ```code block```. "
        f"Limited to {_MAX_MESSAGES_PER_RUN} messages per run."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "webhook_url": {
                "type": "string",
                "description": "Slack Incoming Webhook URL (https://hooks.slack.com/services/...)",
            },
            "message": {
                "type": "string",
                "description": f"Message text to send (max {_MAX_MESSAGE_LEN} chars). Supports Slack mrkdwn formatting.",
            },
            "username": {
                "type": "string",
                "description": "Optional display name override for the bot (max 80 chars)",
            },
        },
        "required": ["webhook_url", "message"],
    }

    def __init__(self) -> None:
        super().__init__()
        self._send_count = 0

    async def _run(
        self,
        webhook_url: str,
        message: str,
        username: str | None = None,
        **kwargs: Any,
    ) -> str:
        self._send_count += 1
        if self._send_count > _MAX_MESSAGES_PER_RUN:
            return f"Error: Slack message limit reached ({_MAX_MESSAGES_PER_RUN} per run)"

        if not _SLACK_WEBHOOK_RE.match(webhook_url):
            return "Error: Invalid Slack webhook URL. Must match https://hooks.slack.com/services/..."

        if not message or not message.strip():
            return "Error: Message cannot be empty"

        # SSRF check for defense-in-depth
        await check_ssrf(webhook_url)

        message = message[:_MAX_MESSAGE_LEN]
        payload: dict[str, Any] = {"text": message}
        if username:
            payload["username"] = username[:80]

        async with httpx.AsyncClient(timeout=_REQUEST_TIMEOUT, follow_redirects=False) as client:
            resp = await client.post(webhook_url, json=payload)

        if resp.status_code == 200 and resp.text == "ok":
            return f"Message sent to Slack successfully ({self._send_count}/{_MAX_MESSAGES_PER_RUN} messages used)"

        return f"Slack API error: HTTP {resp.status_code} — {resp.text[:200]}"
