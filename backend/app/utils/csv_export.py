"""Safe CSV generation for exports.

Uses the stdlib csv module for correct quoting/escaping, plus a guard against
CSV formula injection: a cell beginning with =, +, -, @, or a control char can
execute as a formula when the file is opened in Excel/Sheets. We neutralise such
cells by prefixing a single quote.
"""

from __future__ import annotations

import csv
import io
from typing import Any

_FORMULA_PREFIXES = ("=", "+", "-", "@")
# Tab, carriage return, line feed at the start are also treated as dangerous by
# spreadsheet apps (used to smuggle formulas).
_CONTROL_PREFIXES = ("\t", "\r", "\n")


def _sanitize_cell(value: Any) -> str:
    """Stringify a cell and neutralise spreadsheet formula injection."""
    if value is None:
        return ""
    text = str(value)
    if text and (text[0] in _FORMULA_PREFIXES or text[0] in _CONTROL_PREFIXES):
        return "'" + text
    return text


def rows_to_csv(header: list[str], rows: list[list[Any]]) -> str:
    """Render a header + rows to a CSV string with injection-safe cells."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow([_sanitize_cell(h) for h in header])
    for row in rows:
        writer.writerow([_sanitize_cell(c) for c in row])
    return buf.getvalue()
