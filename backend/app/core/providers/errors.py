"""Unified LLM provider error classification.

Maps provider-specific exceptions (OpenAI, Anthropic, Google) to user-friendly
messages with consistent status codes. Keeps internal details out of user-facing
error messages while providing actionable information.

When is_byok=True (user's own API key), auth errors tell the user to check
their key. When is_byok=False (platform key), auth errors report a platform
issue — the user can't fix it themselves.
"""

from __future__ import annotations

import logging
import re

logger = logging.getLogger(__name__)

# A rate limit that lifts later than this is a used-up quota (daily limit,
# no credits) — retrying only keeps the run waiting for nothing.
QUOTA_RETRY_CEILING_SECONDS = 600
_RETRY_IN = re.compile(r"retry in\s+(?:(\d+)h)?\s*(?:(\d+)m)?\s*(?:([\d.]+)s)?", re.I)
_RETRY_DELAY = re.compile(r"retryDelay['\"]?\s*[:=]\s*['\"]?(\d+)s", re.I)


class QuotaExhaustedError(RuntimeError):
    """The provider's quota is used up for a long while — don't retry."""


def _retry_seconds(raw: str) -> float | None:
    m = _RETRY_IN.search(raw)
    if m and any(m.groups()):
        h, mi, s = m.groups()
        return int(h or 0) * 3600 + int(mi or 0) * 60 + float(s or 0)
    m = _RETRY_DELAY.search(raw)
    return float(m.group(1)) if m else None


def _human(seconds: float) -> str:
    hours, minutes = int(seconds // 3600), int(seconds % 3600 // 60)
    return f"{hours}h {minutes}m" if hours else f"{max(1, minutes)} min"


def quota_exhausted(exc: Exception) -> str | None:
    """A user-facing message when *exc* means the provider quota or credit is
    used up (not a short rate limit), else None."""
    if isinstance(exc, QuotaExhaustedError):
        return str(exc)
    raw = str(exc)
    low = raw.lower()
    module = type(exc).__module__ or ""
    if "credit balance is too low" in low:  # Anthropic (HTTP 400)
        return "AI provider quota is used up: the Anthropic account has no credits left."
    if "insufficient_quota" in low or "no credits remaining" in low:  # OpenAI (HTTP 429)
        return "AI provider quota is used up: the OpenAI account has no credits left."
    if "google" in module or "resource_exhausted" in low:
        wait = _retry_seconds(raw)
        if wait is not None and wait > QUOTA_RETRY_CEILING_SECONDS:
            return f"AI provider quota is used up: the Google AI quota resets in about {_human(wait)}."
        if "perday" in low.replace("_", "").replace(" ", ""):
            return "AI provider quota is used up: the Google AI daily quota is reached."
    return None


_QUOTA_MODEL = re.compile(r"Quota exceeded for metric:[^\n]*?\bmodel:\s*([A-Za-z0-9._\-]+)")


def quota_model(exc: Exception) -> str | None:
    """The one model a used-up quota is about, when the provider says so.
    Google's quotas are per model ("… limit: 0, model: gemini-4-carbon" — a
    model the key's plan doesn't include): that model is out, not the provider."""
    models = set(_QUOTA_MODEL.findall(str(exc)))
    return models.pop() if len(models) == 1 else None


def classify_llm_error(exc: Exception, *, is_byok: bool = False) -> str:
    """Convert a provider exception into a user-friendly error message.

    Checks exception class hierarchy and status codes from all three providers
    (OpenAI, Anthropic, Google) to produce a clear, actionable message.
    """
    exc_type = type(exc).__name__
    exc_module = type(exc).__module__ or ""
    status_code = _extract_status_code(exc)

    quota = quota_exhausted(exc)
    if quota:
        return quota
    if exc_type == "CircuitOpenError":  # our breaker after repeated provider failures / rate limits
        return "AI provider is temporarily unavailable or rate-limited. Please try again in a minute."

    # ── Status-code based classification (works across all providers) ──
    if status_code:
        msg = _status_code_message(status_code, is_byok)
        if msg:
            return msg

    # ── Exception-class based classification ──────────────────────────
    # Anthropic SDK
    if "anthropic" in exc_module:
        return _classify_anthropic(exc_type, status_code, is_byok)

    # OpenAI SDK
    if "openai" in exc_module:
        return _classify_openai(exc_type, status_code, is_byok)

    # Google GenAI SDK
    if "google" in exc_module:
        return _classify_google(exc, status_code, is_byok)

    # ── Fallback: keyword matching on error message ───────────────────
    raw = str(exc).lower()
    for keyword, message in _KEYWORD_FALLBACKS:
        if keyword in raw:
            return message

    return ""


def _extract_status_code(exc: Exception) -> int | None:
    """Extract HTTP status code from provider exception."""
    # Anthropic & OpenAI: .status_code attribute
    if hasattr(exc, "status_code"):
        return getattr(exc, "status_code", None)
    # Google: .code attribute
    if hasattr(exc, "code"):
        return getattr(exc, "code", None)
    return None


# ── Status code → user message ────────────────────────────────────────

def _status_code_message(status_code: int, is_byok: bool) -> str | None:
    """Map HTTP status code to user message, varying by key ownership."""
    if status_code == 401:
        if is_byok:
            return "AI provider authentication failed. Please check your API key in Settings."
        return "AI provider authentication failed. Please contact support or try again later."
    if status_code == 403:
        if is_byok:
            return "AI provider access denied. Your API key may lack the required permissions."
        return "AI provider access denied. Please contact support or try again later."
    return _SHARED_STATUS_MESSAGES.get(status_code)


_SHARED_STATUS_MESSAGES: dict[int, str] = {
    400: "The AI provider rejected the request. This may be due to invalid input or unsupported parameters.",
    404: "The requested AI model was not found. Please try a different model.",
    408: "Request to AI provider timed out. Please try again.",
    429: "AI provider rate limit exceeded. Please wait a moment and try again.",
    500: "AI provider internal error. Please try again.",
    502: "AI provider is temporarily unavailable. Please try again.",
    503: "AI provider is overloaded. Please try again later.",
    529: "AI provider is overloaded. Please try again later.",
}


# ── Provider-specific classifiers ─────────────────────────────────────

def _auth_message(provider: str, is_byok: bool) -> str:
    if is_byok:
        return f"{provider} authentication failed. Please check your API key in Settings."
    return f"{provider} authentication error. Please contact support or try again later."


def _permission_message(provider: str, is_byok: bool) -> str:
    if is_byok:
        return f"{provider} access denied. Your API key may lack permissions."
    return f"{provider} access denied. Please contact support or try again later."


def _classify_anthropic(exc_type: str, status_code: int | None, is_byok: bool) -> str:
    if exc_type == "AuthenticationError":
        return _auth_message("Anthropic", is_byok)
    if exc_type == "PermissionDeniedError":
        return _permission_message("Anthropic", is_byok)
    type_map = {
        "RateLimitError": "Anthropic rate limit exceeded. Please wait a moment and try again.",
        "BadRequestError": "Anthropic rejected the request. The input may be too long or contain unsupported content.",
        "APIConnectionError": "Could not connect to Anthropic. Please check your network and try again.",
        "APITimeoutError": "Request to Anthropic timed out. Please try again.",
        "InternalServerError": "Anthropic internal error. Please try again.",
        "APIStatusError": f"Anthropic API error (HTTP {status_code}). Please try again.",
    }
    return type_map.get(exc_type, f"Anthropic error: {exc_type}. Please try again.")


def _classify_openai(exc_type: str, status_code: int | None, is_byok: bool) -> str:
    if exc_type == "AuthenticationError":
        return _auth_message("OpenAI", is_byok)
    if exc_type == "PermissionDeniedError":
        return _permission_message("OpenAI", is_byok)
    type_map = {
        "RateLimitError": "OpenAI rate limit exceeded. Please wait a moment and try again.",
        "BadRequestError": "OpenAI rejected the request. The input may be too long or contain unsupported content.",
        "APIConnectionError": "Could not connect to OpenAI. Please check your network and try again.",
        "APITimeoutError": "Request to OpenAI timed out. Please try again.",
        "InternalServerError": "OpenAI internal error. Please try again.",
        "NotFoundError": "The requested OpenAI model was not found. Please try a different model.",
        "APIStatusError": f"OpenAI API error (HTTP {status_code}). Please try again.",
    }
    return type_map.get(exc_type, f"OpenAI error: {exc_type}. Please try again.")


def _classify_google(exc: Exception, status_code: int | None, is_byok: bool) -> str:
    # Google genai uses ClientError / ServerError with .code
    raw = str(exc).lower()

    if status_code == 429 or "resource_exhausted" in raw:
        return "Google AI rate limit or quota exceeded. Please wait a moment and try again."
    if status_code == 401 or "unauthenticated" in raw:
        return _auth_message("Google AI", is_byok)
    if status_code == 403 or "permission_denied" in raw:
        return _permission_message("Google AI", is_byok)
    if status_code == 400 or "invalid_argument" in raw:
        return "Google AI rejected the request. The input may be too long or contain unsupported content."
    if status_code == 404 or "not_found" in raw:
        return "The requested Google AI model was not found. Please try a different model."
    if "safety" in raw:
        return "Google AI blocked the response due to safety filters. Try rephrasing your request."
    if status_code and status_code >= 500:
        return "Google AI internal error. Please try again."

    return f"Google AI error (HTTP {status_code or '?'}). Please try again."


# ── Keyword fallbacks (for errors that escape provider classification) ─

_KEYWORD_FALLBACKS: list[tuple[str, str]] = [
    ("rate limit", "AI provider rate limit exceeded. Please wait a moment and try again."),
    ("quota", "AI provider quota exceeded. Please check your plan or try again later."),
    ("safety", "The AI model declined to respond due to content safety filters."),
    ("content filter", "The AI model blocked the response. Try rephrasing your request."),
    ("context length", "Input too long for this AI model. Try a shorter prompt or fewer attachments."),
    ("token limit", "Input exceeds the model's token limit. Try a shorter prompt."),
    ("cannot resolve hostname", "Could not resolve the provided URL. Please check the address."),
    ("resolves to a private", "The URL points to an internal address and is blocked for security."),
    ("timeout", "Request to AI provider timed out. Please try again."),
    ("connection", "Could not connect to AI provider. Please try again."),
]


# ── High-level error sanitizer ────────────────────────────────────────

_SAFE_ERROR_PREFIXES = [
    "Budget limit exceeded for this run",
    "Not enough credits to go on",
    "Max steps",
    "Exceeded MAX_TOOL_CALLS",
    "Gemini returned no candidates",
    "Gemini returned empty content",
    "No usable sources were found",  # Deep Research found nothing to report on
    "AI provider quota is used up",
    "Answer didn't match the output schema",
    "Invalid output schema",
    "Blocked by guardrails",
]


def sanitize_error(exc: Exception, *, is_byok: bool = False) -> str:
    """Return a user-safe error message. Hide internal details.

    Uses exception class + status code for provider errors (OpenAI, Anthropic,
    Google) via classify_llm_error(), then falls back to prefix matching for
    engine-level errors.

    When is_byok=True, auth/key errors tell the user to check *their* key.
    When is_byok=False (platform key), auth errors are reported as a
    platform-side issue so users don't try to fix something they can't.
    """
    provider_msg = classify_llm_error(exc, is_byok=is_byok)
    if provider_msg:
        return provider_msg

    raw = str(exc)
    for prefix in _SAFE_ERROR_PREFIXES:
        if raw.startswith(prefix):
            return raw[:200]

    return "An internal error occurred while running your agent. Please try again."
