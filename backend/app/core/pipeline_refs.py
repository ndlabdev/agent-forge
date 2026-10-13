"""How the steps of a multi-step agent refer to each other.

A step is named by its id — fixed for the life of the step — never by its
place in the list, so moving or removing a step can't make another step mean
something else. What a task (or an approval's question, or a step's "only
when") may name:

    {{input}}                       what the agent was asked
    {{previous}}                    the latest result above this step
    {{step:<id>.result}}            the result of a step
    {{step:<id>.<n>.result}}        the result of the n-th agent of a parallel step
    {{step:<id>.output.<field>}}    a field of a step's structured output

People (and the API) may write a step by its number instead — {{step_2.result}}
— which is turned into the id when the steps are saved.

Pure functions: no database, no clock.
"""

from __future__ import annotations

import json
import re
import secrets
from dataclasses import dataclass, field
from typing import Any, Callable

ID = re.compile(r"[a-z0-9]{4,16}")
_FIELD = r"[A-Za-z_][\w]{0,63}"
_EXPR = re.compile(
    rf"(?P<plain>input|previous)"
    rf"|(?:step:(?P<id>[a-z0-9]{{4,16}})|step_(?P<number>\d{{1,3}}))"
    rf"(?:\.(?P<branch>\d{{1,2}}))?\.(?:result|output\.(?P<field>{_FIELD}))"
)
_BRACED = re.compile(r"\{\{\s*([^{}]{1,120}?)\s*\}\}")

OPERATORS = ("is", "is_not", "contains", "not_contains", "has_result", "no_result")
# Operators that compare with nothing.
VALUE_LESS = frozenset({"has_result", "no_result"})


class RefError(ValueError):
    """A reference that can't be used; the message is for the person editing the steps."""


@dataclass(frozen=True)
class Ref:
    kind: str  # "input" | "previous" | "step"
    step_id: str | None = None
    number: int | None = None  # set instead of step_id when written by number
    branch: int | None = None  # 1-based agent of a parallel step
    field: str | None = None

    def text(self) -> str:
        if self.kind != "step":
            return self.kind
        head = f"step:{self.step_id}" if self.step_id else f"step_{self.number}"
        branch = f".{self.branch}" if self.branch else ""
        return f"{head}{branch}.{'output.' + self.field if self.field else 'result'}"


def new_id() -> str:
    return secrets.token_hex(4)


def parse(expression: str) -> Ref | None:
    """The reference *expression* (what stands between the braces), or None."""
    m = _EXPR.fullmatch(expression.strip())
    if not m:
        return None
    if m.group("plain"):
        return Ref(kind=m.group("plain"))
    return Ref(kind="step", step_id=m.group("id"), number=int(m.group("number")) if m.group("number") else None,
               branch=int(m.group("branch")) if m.group("branch") else None, field=m.group("field"))


def refs_in(template: str) -> list[Ref]:
    return [ref for ref in (parse(m.group(1)) for m in _BRACED.finditer(template or "")) if ref]


def rewrite(template: str, change: Callable[[Ref], Ref]) -> str:
    """*template* with every reference replaced by change(reference). Text
    between braces that isn't a reference is left exactly as it is."""
    def swap(m: re.Match) -> str:
        ref = parse(m.group(1))
        return m.group(0) if ref is None else "{{" + change(ref).text() + "}}"
    return _BRACED.sub(swap, template or "")


def to_ids(template: str, id_of_number: dict[int, str]) -> str:
    """Steps written by number become steps named by id."""
    def change(ref: Ref) -> Ref:
        if ref.kind != "step" or ref.step_id:
            return ref
        if ref.number not in id_of_number:
            raise RefError(f"names step {ref.number}, which doesn't exist")
        return Ref(kind="step", step_id=id_of_number[ref.number], branch=ref.branch, field=ref.field)
    return rewrite(template, change)


def bare(expression: str) -> str:
    """A reference given with or without its braces, without them."""
    m = _BRACED.fullmatch(expression.strip())
    return (m.group(1) if m else expression).strip()


# ── When a run reads them ────────────────────────────────────


@dataclass
class Context:
    """What the steps before this one left behind, in one run."""
    input: str = ""
    number_of_id: dict[str, int] = field(default_factory=dict)
    results: dict[int, str] = field(default_factory=dict)
    outputs: dict[int, dict] = field(default_factory=dict)
    branches: dict[int, list[str]] = field(default_factory=dict)
    previous: str = ""
    # How much of one result goes into a task (None: all of it — a condition reads the whole).
    clip: int | None = None


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _clip(text: str, limit: int | None) -> str:
    if limit is None or len(text) <= limit:
        return text
    return f"{text[:limit]}\n\n[… shortened: {len(text) - limit} more characters not shown]"


def value_of(ref: Ref, ctx: Context) -> str:
    if ref.kind == "input":
        return ctx.input
    if ref.kind == "previous":
        return _clip(ctx.previous, ctx.clip)
    number = ctx.number_of_id.get(ref.step_id) if ref.step_id else ref.number
    if number is None:
        return ""
    if ref.field:
        return _clip(_as_text((ctx.outputs.get(number) or {}).get(ref.field)), ctx.clip)
    if ref.branch:
        results = ctx.branches.get(number) or []
        return _clip(results[ref.branch - 1] if 0 < ref.branch <= len(results) else "", ctx.clip)
    return _clip(ctx.results.get(number, ""), ctx.clip)


def resolve(template: str, ctx: Context) -> str:
    """*template* with its references filled in — in one pass, so a value that
    itself contains {{…}} is text and is never filled in again."""
    def fill(m: re.Match) -> str:
        ref = parse(m.group(1))
        return m.group(0) if ref is None else value_of(ref, ctx)
    return _BRACED.sub(fill, template or "")


# ── "Only run this step when…" ───────────────────────────────

_EDGE = " \t\r\n\"'“”‘’`"
_TRAILING = ".!?,;:"


def _plain(text: str) -> str:
    """For "is": case, surrounding space and quotes, and closing punctuation don't count."""
    text = text.strip(_EDGE).rstrip(_TRAILING).strip(_EDGE)
    return re.sub(r"\s+", " ", text).casefold()


def _has_word(text: str, wanted: str) -> bool:
    """Whether *wanted* is in *text* as whole words: "approved" is not in "disapproved"."""
    wanted = re.sub(r"\s+", " ", wanted.strip()).casefold()
    if not wanted:
        return False
    pattern = r"(?<!\w)" + r"\s+".join(re.escape(part) for part in wanted.split(" ")) + r"(?!\w)"
    return re.search(pattern, text.casefold()) is not None


def evaluate(operator: str, actual: str, expected: str = "") -> bool:
    if operator == "is":
        return _plain(actual) == _plain(expected)
    if operator == "is_not":
        return _plain(actual) != _plain(expected)
    if operator == "contains":
        return _has_word(actual, expected)
    if operator == "not_contains":
        return not _has_word(actual, expected)
    if operator == "has_result":
        return bool(actual.strip())
    if operator == "no_result":
        return not actual.strip()
    return False
