import re
from typing import Any

import httpx

from app.tools._ssrf import resolve_pinned
from app.tools.base import Tool

_SLACK_WEBHOOK_RE = re.compile(r"^https://hooks\.slack\.com/services/[A-Za-z0-9/]+$")
_MAX_MESSAGES_PER_RUN = 10
_MAX_MESSAGE_LEN = 3_000
_REQUEST_TIMEOUT = 15


DEFAULT_SECRET = "SLACK_WEBHOOK_URL"


class SlackNotifyTool(Tool):
    """Posts through a Slack incoming webhook saved as a secret — the URL (which
    anyone holding it can post with) never goes through the model. A run that
    still passes ``webhook_url`` itself (an agent made before) keeps working."""

    name = "slack_notify"
    description = (
        "Send a message to a Slack channel, through the incoming webhook saved as the secret "
        f"{DEFAULT_SECRET} (or the secret named in webhook_secret). Never ask for or write the webhook URL."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "webhook_secret": {
                "type": "string",
                "maxLength": 100,
                "description": f"Name of the saved secret holding the webhook URL (default {DEFAULT_SECRET})",
            },
            "message": {
                "type": "string",
                "maxLength": _MAX_MESSAGE_LEN,
            },
            "username": {
                "type": "string",
                "maxLength": 80,
                "description": "Bot name override",
            },
        },
        "required": ["message"],
    }

    def __init__(self) -> None:
        super().__init__()
        self._send_count = 0

    async def _run(
        self,
        message: str,
        username: str | None = None,
        webhook_secret: str | None = None,
        webhook_url: str | None = None,
        **kwargs: Any,
    ) -> str:
        self._send_count += 1
        if self._send_count > _MAX_MESSAGES_PER_RUN:
            return f"Error: Slack message limit reached ({_MAX_MESSAGES_PER_RUN} per run)"

        if not webhook_url:
            name = (webhook_secret or DEFAULT_SECRET).strip()
            webhook_url = await self._saved_secret(name)
            if not webhook_url:
                return (f"Error: no Slack webhook saved as the secret {name}. Ask the user to add their Slack "
                        f"incoming-webhook URL in Settings → Secrets under that name — don't ask for the URL itself.")

        if not _SLACK_WEBHOOK_RE.match(webhook_url):
            return "Error: Invalid Slack webhook URL. Must match https://hooks.slack.com/services/..."

        if not message or not message.strip():
            return "Error: Message cannot be empty"

        # SSRF check + pin the connection to the validated IP (defeats DNS
        # rebinding) for defense-in-depth.
        pinned_url, host_header, extensions = await resolve_pinned(webhook_url)

        message = message[:_MAX_MESSAGE_LEN]
        payload: dict[str, Any] = {"text": message}
        if username:
            payload["username"] = username[:80]

        async with httpx.AsyncClient(timeout=_REQUEST_TIMEOUT, follow_redirects=False) as client:
            resp = await client.post(pinned_url, json=payload, headers={"Host": host_header}, extensions=extensions)

        if resp.status_code == 200 and resp.text == "ok":
            return "Sent."

        return f"Slack error: HTTP {resp.status_code} — {resp.text[:200]}"
