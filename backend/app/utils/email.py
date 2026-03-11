import logging

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

_RESEND_API_URL = "https://api.resend.com/emails"
_DEFAULT_FROM = "AgentForge <noreply@agentforge.io>"


async def send_email(to: str, subject: str, html: str) -> None:
    """Send an email via Resend API. Silently skips if RESEND_API_KEY is not configured."""
    if not settings.RESEND_API_KEY:
        return

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                _RESEND_API_URL,
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json={
                    "from": _DEFAULT_FROM,
                    "to": [to],
                    "subject": subject,
                    "html": html,
                },
            )
            response.raise_for_status()
    except httpx.TimeoutException:
        logger.warning("Email delivery timed out to=%s subject=%s", to, subject)
    except httpx.HTTPStatusError as exc:
        logger.error("Email delivery failed to=%s status=%d", to, exc.response.status_code)
    except httpx.HTTPError as exc:
        logger.error("Email delivery error to=%s error=%s", to, str(exc))
