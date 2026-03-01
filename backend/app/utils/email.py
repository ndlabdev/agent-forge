import httpx

from app.config import get_settings

settings = get_settings()

_RESEND_API_URL = "https://api.resend.com/emails"
_DEFAULT_FROM = "AgentForge <noreply@agentforge.io>"


async def send_email(to: str, subject: str, html: str) -> None:
    """Send an email via Resend API. Silently skips if RESEND_API_KEY is not configured."""
    if not settings.RESEND_API_KEY:
        return

    async with httpx.AsyncClient(timeout=15) as client:
        await client.post(
            _RESEND_API_URL,
            headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
            json={
                "from": _DEFAULT_FROM,
                "to": [to],
                "subject": subject,
                "html": html,
            },
        )
