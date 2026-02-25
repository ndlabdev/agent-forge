from typing import Any

import httpx

from app.config import get_settings
from app.tools.base import Tool

settings = get_settings()

_RESEND_API_URL = "https://api.resend.com/emails"
_DEFAULT_FROM = "AgentForge <noreply@agentforge.io>"


class EmailSendTool(Tool):
    name = "email_send"
    description = (
        "Send an email via Resend API. "
        "Use for notifications, reports, or outreach. "
        "Requires RESEND_API_KEY to be configured."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "to": {
                "type": "string",
                "description": "Recipient email address",
            },
            "subject": {
                "type": "string",
                "description": "Email subject line",
            },
            "body": {
                "type": "string",
                "description": "Email body — plain text or HTML",
            },
            "from_email": {
                "type": "string",
                "description": f'Sender address. Default: "{_DEFAULT_FROM}"',
            },
        },
        "required": ["to", "subject", "body"],
    }

    async def _run(
        self,
        to: str,
        subject: str,
        body: str,
        from_email: str = _DEFAULT_FROM,
        **kwargs: Any,
    ) -> str:
        if not settings.RESEND_API_KEY:
            return "Error: RESEND_API_KEY is not configured. Set it in .env to enable email sending."

        payload = {
            "from": from_email,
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
            return f"Email sent successfully to {to}. ID: {email_id}"

        return f"Failed to send email: HTTP {resp.status_code} — {resp.text[:200]}"
