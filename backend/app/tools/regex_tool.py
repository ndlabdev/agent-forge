import re
import signal
from typing import Any

from app.tools.base import Tool

_MAX_PATTERN_LEN = 1_000
_MAX_TEXT_BYTES = 100_000  # 100KB
_MAX_FINDALL_RESULTS = 200
_REGEX_TIMEOUT = 5  # seconds — prevents catastrophic backtracking (ReDoS)

_FLAG_MAP = {
    "IGNORECASE": re.IGNORECASE,
    "MULTILINE": re.MULTILINE,
    "DOTALL": re.DOTALL,
}


class RegexTool(Tool):
    name = "regex_tool"
    description = (
        "Test a regular expression pattern against text. "
        "Supports findall (all matches), search (first match), match (from start), "
        "and sub (replace matches). Returns matched groups or replacement result. "
        "Uses Python regex syntax."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "pattern": {
                "type": "string",
                "description": "Regular expression pattern (Python re syntax)",
            },
            "text": {
                "type": "string",
                "description": "Text to apply the pattern to",
            },
            "operation": {
                "type": "string",
                "enum": ["findall", "search", "match", "sub"],
                "description": (
                    "'findall' returns all non-overlapping matches, "
                    "'search' finds first match anywhere, "
                    "'match' checks from the start, "
                    "'sub' replaces matches"
                ),
            },
            "replacement": {
                "type": "string",
                "description": "For 'sub': the replacement string (supports \\1 backreferences)",
            },
            "flags": {
                "type": "array",
                "items": {
                    "type": "string",
                    "enum": ["IGNORECASE", "MULTILINE", "DOTALL"],
                },
                "description": "Optional regex flags",
            },
        },
        "required": ["pattern", "text", "operation"],
    }

    async def _run(
        self,
        pattern: str,
        text: str,
        operation: str,
        replacement: str = "",
        flags: list[str] | None = None,
        **kwargs: Any,
    ) -> str:
        if not pattern or not pattern.strip():
            raise ValueError("Pattern cannot be empty")
        if len(pattern) > _MAX_PATTERN_LEN:
            raise ValueError(f"Pattern too long (max {_MAX_PATTERN_LEN} chars)")
        if len(text.encode("utf-8", errors="replace")) > _MAX_TEXT_BYTES:
            raise ValueError(f"Text too large (max {_MAX_TEXT_BYTES // 1024}KB)")

        combined_flags = 0
        for f in flags or []:
            combined_flags |= _FLAG_MAP.get(f, 0)

        try:
            compiled = re.compile(pattern, combined_flags)
        except re.error as exc:
            raise ValueError(f"Invalid regex pattern: {exc}") from exc

        # SIGALRM timeout to prevent ReDoS (catastrophic backtracking)
        def _timeout_handler(signum, frame):
            raise TimeoutError("Regex timed out")

        old_handler = signal.signal(signal.SIGALRM, _timeout_handler)
        signal.alarm(_REGEX_TIMEOUT)
        try:
            return self._execute_op(compiled, pattern, text, operation, replacement)
        except TimeoutError:
            raise ValueError("Regex execution timed out — pattern may cause catastrophic backtracking")
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old_handler)

    @staticmethod
    def _execute_op(
        compiled: re.Pattern, pattern: str, text: str, operation: str, replacement: str,
    ) -> str:
        if operation == "findall":
            matches = compiled.findall(text)
            if not matches:
                return f"Pattern '{pattern}': no matches found"
            truncated = matches[:_MAX_FINDALL_RESULTS]
            note = f" (showing first {_MAX_FINDALL_RESULTS})" if len(matches) > _MAX_FINDALL_RESULTS else ""
            lines = [f"Pattern '{pattern}': {len(matches)} match(es){note}:"]
            for i, m in enumerate(truncated, 1):
                lines.append(f"  {i}. {m!r}")
            return "\n".join(lines)

        if operation == "search":
            m = compiled.search(text)
            if not m:
                return f"Pattern '{pattern}': no match found"
            result = f"Pattern '{pattern}': match at position {m.start()}-{m.end()}\nMatch: {m.group(0)!r}"
            if m.groups():
                result += f"\nGroups: {m.groups()!r}"
            return result

        if operation == "match":
            m = compiled.match(text)
            if not m:
                return f"Pattern '{pattern}': no match at start of text"
            result = f"Pattern '{pattern}': matched — {m.group(0)!r}"
            if m.groups():
                result += f"\nGroups: {m.groups()!r}"
            return result

        if operation == "sub":
            output, count = compiled.subn(replacement, text)
            return f"Pattern '{pattern}': {count} replacement(s) made.\nResult:\n{output}"

        raise ValueError(f"Unknown operation: '{operation}'")
