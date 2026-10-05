import logging
import re
from typing import Any

import httpx

from app.config import get_settings
from app.tools.base import Tool

settings = get_settings()

_RESEND_API_URL = "https://api.resend.com/emails"
_DEFAULT_FROM = "AgentForge <noreply@agentforge.io>"

# Max emails per agent run to prevent abuse
_MAX_EMAILS_PER_RUN = 5
_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")


class EmailSendTool(Tool):
    name = "email_send"
    description = "Send an email to a recipient with a subject and body (plain text or HTML)."
    input_schema = {
        "type": "object",
        "properties": {
            "to": {
                "type": "string",
                "format": "email",
            },
            "subject": {
                "type": "string",
                "maxLength": 200,
            },
            "body": {
                "type": "string",
                "maxLength": 50000,
                "description": "Plain text or HTML",
            },
        },
        "required": ["to", "subject", "body"],
    }

    def __init__(self) -> None:
        super().__init__()
        self._send_count = 0

    async def _run(
        self,
        to: str,
        subject: str,
        body: str,
        **kwargs: Any,
    ) -> str:
        if not settings.RESEND_API_KEY:
            # The agent may repeat this to the user: no configuration names.
            logging.getLogger(__name__).warning("email_send_unconfigured: RESEND_API_KEY is empty")
            return "Error: email sending isn't available on this platform right now. Tell the user the email was not sent."

        # Rate limit per run
        self._send_count += 1
        if self._send_count > _MAX_EMAILS_PER_RUN:
            return f"Error: Email limit reached ({_MAX_EMAILS_PER_RUN} per run). Cannot send more emails."

        # Validate email format
        if not _EMAIL_RE.match(to):
            return f"Error: Invalid email address format: {to}"

        # Truncate oversized inputs
        subject = subject[:200]
        body = body[:50_000]

        payload = {
            "from": _DEFAULT_FROM,
            "to": [to],
            "subject": subject,
            "html": body,
        }

        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                _RESEND_API_URL,
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json=payload,
            )

        if resp.status_code in (200, 201):
            email_id = resp.json().get("id", "unknown")
            return f"Sent to {to} (id={email_id})"

        return f"Send failed: HTTP {resp.status_code}"
