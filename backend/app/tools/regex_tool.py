import asyncio
import re
from typing import Any

from app.tools.base import Tool

_MAX_PATTERN_LEN = 1_000
_MAX_TEXT_BYTES = 100_000  # 100KB
_MAX_REPLACEMENT_LEN = 10_000
_MAX_FINDALL_RESULTS = 200
_REGEX_TIMEOUT = 5  # seconds — prevents catastrophic backtracking (ReDoS)

_FLAG_MAP = {
    "IGNORECASE": re.IGNORECASE,
    "MULTILINE": re.MULTILINE,
    "DOTALL": re.DOTALL,
}


class RegexTool(Tool):
    name = "regex_tool"
    parallel_safe = True  # reads only
    description = "Apply a regex pattern to text. Supports findall, search, match, and substitution."
    input_schema = {
        "type": "object",
        "properties": {
            "pattern": {
                "type": "string",
                "maxLength": _MAX_PATTERN_LEN,
            },
            "text": {
                "type": "string",
            },
            "operation": {
                "type": "string",
                "enum": ["findall", "search", "match", "sub"],
            },
            "replacement": {
                "type": "string",
                "description": "For sub",
            },
            "flags": {
                "type": "array",
                "items": {
                    "type": "string",
                    "enum": ["IGNORECASE", "MULTILINE", "DOTALL"],
                },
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
        if operation == "sub" and len(replacement) > _MAX_REPLACEMENT_LEN:
            raise ValueError(f"Replacement too long (max {_MAX_REPLACEMENT_LEN} chars)")

        combined_flags = 0
        for f in flags or []:
            if f not in _FLAG_MAP:
                raise ValueError(f"Unknown regex flag: '{f}'. Allowed: {', '.join(_FLAG_MAP)}")
            combined_flags |= _FLAG_MAP[f]

        try:
            compiled = re.compile(pattern, combined_flags)
        except re.error as exc:
            raise ValueError(f"Invalid regex pattern: {exc}") from exc

        # Run regex in thread executor with timeout to prevent ReDoS
        loop = asyncio.get_running_loop()
        try:
            return await asyncio.wait_for(
                loop.run_in_executor(
                    None, self._execute_op, compiled, pattern, text, operation, replacement,
                ),
                timeout=_REGEX_TIMEOUT,
            )
        except TimeoutError:
            raise ValueError("Regex execution timed out — pattern may cause catastrophic backtracking")

    @staticmethod
    def _execute_op(
        compiled: re.Pattern, pattern: str, text: str, operation: str, replacement: str,
    ) -> str:
        if operation == "findall":
            matches = compiled.findall(text)
            if not matches:
                return "No matches."
            truncated = matches[:_MAX_FINDALL_RESULTS]
            note = f" (first {_MAX_FINDALL_RESULTS})" if len(matches) > _MAX_FINDALL_RESULTS else ""
            lines = [f"{len(matches)} match(es){note}:"]
            for m in truncated:
                lines.append(repr(m))
            return "\n".join(lines)

        if operation == "search":
            m = compiled.search(text)
            if not m:
                return "No match."
            result = f"Pos {m.start()}-{m.end()}: {m.group(0)!r}"
            if m.groups():
                result += f"\nGroups: {m.groups()!r}"
            return result

        if operation == "match":
            m = compiled.match(text)
            if not m:
                return "No match at start."
            result = repr(m.group(0))
            if m.groups():
                result += f"\nGroups: {m.groups()!r}"
            return result

        if operation == "sub":
            # Pre-cap matches so we can't blow memory before the post-hoc check.
            # Worst-case output ≈ len(text) + max_matches*len(replacement).
            max_matches = _MAX_FINDALL_RESULTS  # 200
            projected = len(text) + max_matches * len(replacement)
            if projected > _MAX_TEXT_BYTES * 2:
                raise ValueError(
                    "Substitution would exceed the size limit. "
                    "Use a shorter replacement or restrict the pattern."
                )
            output, count = compiled.subn(replacement, text, count=max_matches)
            if len(output) > _MAX_TEXT_BYTES * 2:
                raise ValueError(
                    f"Substitution output too large ({len(output)} chars)."
                )
            return f"{count} replacement(s):\n{output}"

        raise ValueError(f"Unknown operation: '{operation}'")
