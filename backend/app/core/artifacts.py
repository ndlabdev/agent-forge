"""Artifacts: structured visual output of a run — chart, table, diagram,
document, html (docs/features/artifacts.md).

Everything an agent puts in an artifact is untrusted (prompt injection can
reach it). This module validates and normalises it before it is stored:
- chart / table are data only (rendered by trusted components); labels may
  not carry markup;
- diagram (Mermaid) and html are code, rendered only in the browser's
  sandboxed iframe; html loses the elements that could navigate or rebase
  that frame;
- every number in a chart or table is checked against the run's own evidence
  (task, conversation, tool results, cited sources): the data check is shown
  to the reader, so a value the agent made up is flagged instead of trusted.
"""

from __future__ import annotations

import math
import re
from typing import Any

TYPES = ("chart", "table", "diagram", "document", "html")
CHART_KINDS = ("bar", "line", "area", "donut")
COLUMN_TYPES = ("text", "number", "percent", "currency", "date")

MAX_TITLE = 200
MAX_LABEL = 120
MAX_SERIES = 10
MAX_POINTS = 200
MAX_COLUMNS = 20
MAX_ROWS = 500
MAX_CELL = 500
MAX_MERMAID = 20_000
MAX_MARKDOWN = 100_000
MAX_HTML = 200_000
MAX_NOTE = 1_000

_MARKUP = re.compile(r"[<>]")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SOURCE_ID = re.compile(r"^S\d{1,4}$")
# Elements that could navigate or rebase the sandboxed frame (it blocks the rest).
_HTML_STRIP = re.compile(r"<\s*(meta|base)\b[^>]*>", re.I)


class ArtifactError(ValueError):
    """Invalid artifact input — the message tells the agent what to fix."""


def clean_text(value: Any, limit: int, field: str, required: bool = True) -> str:
    text = _CONTROL.sub("", str(value if value is not None else "")).strip()
    text = _MARKUP.sub("", text)  # plain text only: no markup in labels / titles
    if required and not text:
        raise ArtifactError(f"'{field}' is required")
    if len(text) > limit:
        raise ArtifactError(f"'{field}' is longer than {limit} characters")
    return text


def _number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ArtifactError(f"{field}: every value must be a number")
    if not math.isfinite(value):
        raise ArtifactError(f"{field}: values must be finite numbers")
    return float(value)


# ── numbers in text ──────────────────────────────────────────

_NUM = re.compile(r"(?<![\w.,])-?\d{1,3}(?:([.,  ])\d{3})+(?:[.,]\d+)?(?![\d])|(?<![\w.,])-?\d+(?:[.,]\d+)?")
_SCALE = re.compile(r"\s*(tỷ|tỉ|billion|bn|triệu|million|mn|nghìn|ngàn|thousand|k|m|b)\b", re.I)
_SCALES = {"tỷ": 1e9, "tỉ": 1e9, "billion": 1e9, "bn": 1e9, "b": 1e9, "triệu": 1e6, "million": 1e6, "mn": 1e6,
           "m": 1e6, "nghìn": 1e3, "ngàn": 1e3, "thousand": 1e3, "k": 1e3}


def parse_number(text: str) -> list[float]:
    """All plausible readings of one written number: "1,234.5" (US),
    "1.234,5" (VN/EU), "35,5" (decimal comma), "1.234" (either)."""
    s = text.strip().replace(" ", " ")
    neg = s.startswith("-")
    s = s.lstrip("-").replace(" ", "")
    out: set[float] = set()
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):  # 1.234,5
            out.add(float(s.replace(".", "").replace(",", ".")))
        else:  # 1,234.5
            out.add(float(s.replace(",", "")))
    elif "," in s or "." in s:
        sep = "," if "," in s else "."
        parts = s.split(sep)
        if len(parts) > 2:  # 1.234.567 — thousands
            out.add(float("".join(parts)))
        else:
            out.add(float(f"{parts[0]}.{parts[1]}"))  # decimal
            if len(parts[1]) == 3:  # 1,234 / 1.234 may also be thousands
                out.add(float(parts[0] + parts[1]))
    else:
        out.add(float(s))
    return [-v if neg else v for v in out]


def evidence_numbers(text: str) -> set[float]:
    """Every number readable in the evidence, with scale words applied
    ("269 triệu" → 269 and 269000000) and percentages kept as written."""
    found: set[float] = set()
    for m in _NUM.finditer(text or ""):
        try:
            values = parse_number(m.group(0))
        except ValueError:
            continue
        scale = _SCALE.match(text, m.end())
        for v in values:
            found.add(v)
            if scale:
                found.add(v * _SCALES[scale.group(1).lower()])
    return found


def _decimals(v: float) -> int:
    s = repr(v)
    return len(s.split(".")[1].rstrip("0")) if "." in s and "e" not in s else 0


_RESCALE = (1, 100, 1 / 100, 1e-3, 1e-6, 1e-9)  # as is · fraction ↔ percent · in thousands / millions / billions


def grounded(value: float, pool: set[float]) -> bool:
    """A value matches evidence if it is the same number rounded to the
    precision it is shown with (35.5 ↔ 35.48, but not 35.6), possibly as a
    fraction / percent or in thousands / millions / billions (8.4 ↔ 8,435,700)."""
    tol = 0.5 * 10 ** -_decimals(value) + 1e-9 * abs(value)
    return any(abs(value - e * k) <= tol for e in pool for k in _RESCALE)


# Tools that only compute from what the agent typed into them. Their output is
# evidence only when the numbers typed in are evidence themselves — otherwise
# `print([261.92, 271.58])` would turn numbers recalled from memory into "sources".
COMPUTE_TOOLS = frozenset({"code_execute", "calculator", "json_transform", "regex_tool"})
_CONSTANTS = {24.0, 30.0, 31.0, 52.0, 60.0, 100.0, 365.0, 366.0, 1000.0, 1024.0, 1e6, 1e9}


def _constant(v: float) -> bool:
    """Numbers code uses as constants (indices, rounding, unit factors) — not data."""
    return v == int(v) and (abs(v) <= 12 or abs(v) in _CONSTANTS)


def _strings(value: Any) -> list[str]:
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return [str(value)] if value is not None else []


def evidence_pool(texts: list[str], calls: list[dict], extra: Any = ()) -> set[float]:
    """Numbers a run's artifacts may use. texts: what the user and the agent's
    configuration supplied, retrieved sources. calls: tool calls in run order,
    {name, input, result} — a retrieval result always counts; a compute
    result counts only if every non-constant number in its input was already
    in the pool (call-level taint)."""
    pool = evidence_numbers("\n".join(texts)) | {float(n) for n in extra}
    for call in calls:
        if call.get("name") in COMPUTE_TOOLS:
            typed = evidence_numbers("\n".join(_strings(call.get("input"))))
            if any(not _constant(v) and not grounded(v, pool) for v in typed):
                continue
        pool |= evidence_numbers(str(call.get("result") or ""))
    return pool


def data_check(values: list[float], pool: set[float]) -> dict:
    """{status, checked, grounded, missing[]} — status: verified (all found),
    partial, unverified (none found) or no_numbers."""
    if not values:
        return {"status": "no_numbers", "checked": 0, "grounded": 0, "missing": []}
    missing = [v for v in values if not grounded(v, pool)]
    ok = len(values) - len(missing)
    status = "verified" if not missing else ("unverified" if ok == 0 else "partial")
    unique_missing = list(dict.fromkeys(_fmt(v) for v in missing))
    return {"status": status, "checked": len(values), "grounded": ok, "missing": unique_missing[:20]}


def _fmt(v: float) -> str:
    return str(int(v)) if v == int(v) else f"{v:g}"


# ── per type ─────────────────────────────────────────────────


def _chart(spec: dict) -> tuple[dict, list[float], list[str]]:
    kind = spec.get("kind")
    if kind not in CHART_KINDS:
        raise ArtifactError(f"chart.kind is required: one of {', '.join(CHART_KINDS)}")
    labels = spec.get("labels")
    if not isinstance(labels, list) or not 1 <= len(labels) <= MAX_POINTS:
        raise ArtifactError(f"chart.labels: 1–{MAX_POINTS} category / x labels")
    labels = [clean_text(x, MAX_LABEL, "chart.labels[]") for x in labels]
    series = spec.get("series")
    if not isinstance(series, list) or not 1 <= len(series) <= MAX_SERIES:
        raise ArtifactError(f"chart.series: 1–{MAX_SERIES} series")
    if kind == "donut" and len(series) != 1:
        raise ArtifactError("a donut chart has exactly one series")
    out_series, values, warnings = [], [], []
    for i, s in enumerate(series):
        if not isinstance(s, dict):
            raise ArtifactError("chart.series[]: objects with 'name' and 'values'")
        vals = s.get("values")
        if not isinstance(vals, list) or len(vals) != len(labels):
            raise ArtifactError(f"chart.series[{i}].values must have one number per label ({len(labels)})")
        nums = [_number(v, f"chart.series[{i}].values") for v in vals]
        if kind == "donut" and any(v < 0 for v in nums):
            raise ArtifactError("donut values can't be negative")
        out_series.append({"name": clean_text(s.get("name") or f"Series {i + 1}", MAX_LABEL, "series.name"),
                           "values": nums})
        values.extend(nums)
    unit = clean_text(spec.get("unit") or "", 40, "chart.unit", required=False)
    if kind == "donut" and unit in ("%", "percent") and abs(sum(out_series[0]["values"]) - 100) > 1:
        warnings.append(f"the shares add up to {sum(out_series[0]['values']):g}%, not 100%")
    out = {"kind": kind, "labels": labels, "series": out_series, "unit": unit,
           "x_label": clean_text(spec.get("x_label") or "", MAX_LABEL, "chart.x_label", required=False),
           "y_label": clean_text(spec.get("y_label") or "", MAX_LABEL, "chart.y_label", required=False),
           "stacked": bool(spec.get("stacked")) and kind in ("bar", "area")}
    if kind != "donut" and not (out["y_label"] or unit):
        raise ArtifactError("chart: give a y_label or a unit so readers know what the numbers measure")
    return out, values, warnings


def _cell_number(text: str) -> float | None:
    cleaned = re.sub(r"[^\d.,\-]", "", text)
    if not re.search(r"\d", cleaned):
        return None
    try:
        readings = parse_number(cleaned)
    except ValueError:
        return None
    return readings[0] if len(readings) == 1 else max(readings, key=abs)


def _table(spec: dict) -> tuple[dict, list[float], list[str]]:
    columns = spec.get("columns")
    if not isinstance(columns, list) or not 1 <= len(columns) <= MAX_COLUMNS:
        raise ArtifactError(f"table.columns is required: a list of 1–{MAX_COLUMNS} objects {{label, type}}")
    cols = []
    for c in columns:
        if not isinstance(c, dict):
            raise ArtifactError("table.columns[]: objects with 'label' and 'type'")
        ctype = c.get("type") or "text"
        if ctype not in COLUMN_TYPES:
            raise ArtifactError(f"table column type must be one of {', '.join(COLUMN_TYPES)}")
        cols.append({"label": clean_text(c.get("label"), MAX_LABEL, "table.columns[].label"), "type": ctype,
                     "unit": clean_text(c.get("unit") or "", 40, "column.unit", required=False)})
    rows = spec.get("rows")
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS:
        raise ArtifactError(f"table.rows is required: a list of 1–{MAX_ROWS} rows, each a list of cell strings")
    out_rows, values, warnings = [], [], []
    for r_i, row in enumerate(rows):
        if not isinstance(row, list) or len(row) != len(cols):
            raise ArtifactError(f"table.rows[{r_i}] must have {len(cols)} cells")
        cells = []
        for c_i, cell in enumerate(row):
            text = clean_text(cell, MAX_CELL, "table cell", required=False)
            cells.append(text)
            if cols[c_i]["type"] in ("number", "percent", "currency") and text:
                n = _cell_number(text)
                if n is None:
                    raise ArtifactError(f"table.rows[{r_i}][{c_i}]: '{text}' is not a number "
                                        f"(column '{cols[c_i]['label']}' is {cols[c_i]['type']})")
                values.append(n)
        out_rows.append(cells)
    return {"columns": cols, "rows": out_rows}, values, warnings


_FIELDS = {
    "chart": ("kind", "labels", "series", "unit", "x_label", "y_label", "stacked"),
    "table": ("columns", "rows"),
}


def validate(artifact_type: str, data: dict) -> tuple[dict, list[float], list[str]]:
    """→ (spec to store, numbers to check, warnings). Raises ArtifactError."""
    if artifact_type not in TYPES:
        raise ArtifactError(f"type must be one of {', '.join(TYPES)}")
    if artifact_type in ("chart", "table"):
        # Models sometimes put the fields at the top level instead of under
        # "chart" / "table" — accept both shapes.
        spec = data.get(artifact_type)
        if not isinstance(spec, dict) or not spec:
            spec = {k: v for k, v in data.items() if k in _FIELDS[artifact_type]}
        return (_chart if artifact_type == "chart" else _table)(spec)
    if artifact_type == "diagram":
        code = str(data.get("code") or "").strip()
        if not code:
            raise ArtifactError("diagram: 'code' (Mermaid) is required")
        if len(code) > MAX_MERMAID:
            raise ArtifactError(f"diagram code is longer than {MAX_MERMAID} characters")
        return {"syntax": "mermaid", "code": _CONTROL.sub("", code)}, [], []
    if artifact_type == "document":
        md = str(data.get("markdown") or "").strip()
        if not md:
            raise ArtifactError("document: 'markdown' is required")
        if len(md) > MAX_MARKDOWN:
            raise ArtifactError(f"document is longer than {MAX_MARKDOWN} characters")
        return {"markdown": md}, [], []
    html = str(data.get("html") or "").strip()
    if not html:
        raise ArtifactError("html: 'html' is required")
    if len(html) > MAX_HTML:
        raise ArtifactError(f"html is longer than {MAX_HTML} characters")
    return {"html": _HTML_STRIP.sub("", html)}, [], []


def clean_sources(sources: Any, known: set[str]) -> list[str]:
    ids = [str(s).strip() for s in sources or [] if _SOURCE_ID.match(str(s).strip())]
    return [s for s in dict.fromkeys(ids) if s in known][:20]
