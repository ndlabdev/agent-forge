"""A batch made from a table: one task per row, written from a template.

Pure functions — the limits, how `{{column}}` is filled in, and how results
are written back out as CSV. No database, no files: the browser reads the
user's file and sends the rows.
"""

import csv
import io
import json
import re
from typing import Any

MAX_ROWS = 2000
# All the cells together (the form reads files up to 2 MB; an API caller has no such limit).
MAX_TABLE_CHARS = 4_000_000
MAX_COLUMNS = 30
MAX_COLUMN_NAME = 64
MAX_CELL_CHARS = 5_000
MAX_TEMPLATE_CHARS = 10_000
MAX_TASK_CHARS = 10_000

# A column name: letters (any script), digits, underscores and spaces.
_COLUMN = re.compile(r"[\w ]+", re.UNICODE)
_PLACEHOLDER = re.compile(r"\{\{\s*([\w ]+?)\s*\}\}", re.UNICODE)


class TableError(ValueError):
    """The template or the rows can't make a batch; the message is for the user."""


def clean_columns(columns: list[str]) -> list[str]:
    names = [str(c).strip() for c in columns]
    if not 1 <= len(names) <= MAX_COLUMNS:
        raise TableError(f"A table needs 1 to {MAX_COLUMNS} columns")
    for name in names:
        if not name or len(name) > MAX_COLUMN_NAME or not _COLUMN.fullmatch(name):
            raise TableError(
                f"Column name “{name[:40]}” can't be used: letters, digits, spaces and underscores only, "
                f"up to {MAX_COLUMN_NAME} characters")
    if len(set(names)) != len(names):
        raise TableError("Two columns have the same name")
    return names


def placeholders(template: str) -> list[str]:
    """The columns a template uses, each once, in order."""
    return list(dict.fromkeys(m.group(1).strip() for m in _PLACEHOLDER.finditer(template)))


def check_template(template: str, columns: list[str]) -> None:
    used = placeholders(template)
    if not used:
        raise TableError("The template uses no column — write {{column name}} where a row's value goes")
    unknown = [name for name in used if name not in columns]
    if unknown:
        raise TableError(f"The template uses {{{{{unknown[0]}}}}}, which is not a column of the table")


def fill(template: str, row: dict[str, str]) -> str:
    """The template with this row's values. One pass: a value that itself
    contains {{another column}} is text, never filled in again."""
    return _PLACEHOLDER.sub(lambda m: row.get(m.group(1).strip(), m.group(0)), template)


# Cell values that mean "nothing here" (frontend utils/listRows.ts: blankCell).
_BLANK_CELLS = {"", "-", "–", "—", "n/a", "na", "none", "null", "nil", "?"}
_ALNUM = re.compile(r"[^\W_]", re.UNICODE)


def blank_cell(value: str) -> bool:
    text = (value or "").strip()
    if len(text) < 2 and not _ALNUM.search(text):
        return True
    return text.lower() in _BLANK_CELLS


def tasks_from_rows(
    template: str, columns: list[str], rows: list[list[Any]],
) -> list[tuple[dict[str, str], str | None]]:
    """(row as column → value, the task made from it) for every row — None for
    a row whose every column the template uses is blank: it is skipped, kept in
    the table so the one you get back lines up with yours. Raises TableError
    naming the first row that can't be used."""
    template = template.strip()
    if not template or len(template) > MAX_TEMPLATE_CHARS:
        raise TableError(f"The template must be 1 to {MAX_TEMPLATE_CHARS} characters")
    columns = clean_columns(columns)
    check_template(template, columns)
    if not 1 <= len(rows) <= MAX_ROWS:
        raise TableError(f"A batch takes 1 to {MAX_ROWS} rows")
    if sum(len(str(cell)) for cells in rows for cell in cells if cell is not None) > MAX_TABLE_CHARS:
        raise TableError(f"The table is too large: at most {MAX_TABLE_CHARS:,} characters in all")

    used = [m.group(1).strip() for m in _PLACEHOLDER.finditer(template)]
    made: list[tuple[dict[str, str], str | None]] = []
    for number, cells in enumerate(rows, start=1):
        if len(cells) != len(columns):
            raise TableError(f"Row {number} has {len(cells)} values for {len(columns)} columns")
        row = {name: "" if cell is None else str(cell) for name, cell in zip(columns, cells)}
        for name, value in row.items():
            if len(value) > MAX_CELL_CHARS:
                raise TableError(f"Row {number}, column “{name}” is longer than {MAX_CELL_CHARS} characters")
        if all(blank_cell(row.get(name, "")) for name in used):
            made.append((row, None))
            continue
        task = fill(template, row).strip()
        if len(task) > MAX_TASK_CHARS:
            raise TableError(f"Row {number} makes a task longer than {MAX_TASK_CHARS} characters")
        made.append((row, task))
    if all(task is None for _, task in made):
        raise TableError("Every row is empty in the columns the template uses")
    return made


# ── Writing results out ──────────────────────────────────────

# A spreadsheet runs a cell that starts with one of these as a formula. The
# results are written by a model and the rows may come from anyone, so such a
# cell is written as text.
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
# …except a plain number or a phone number (a sign, then only digits, spaces,
# dots and brackets): nothing in it can be a function or a reference, and
# "-5" or "+84 90 123 4567" should arrive as they are.
_PLAIN_NUMBER = re.compile(r"[+-]\d[\d .()]*%?")


def safe_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False)
    text = str(value)
    if text.startswith(_FORMULA_START) and not _PLAIN_NUMBER.fullmatch(text):
        return f"'{text}"
    return text


def csv_line(cells: list[Any]) -> str:
    out = io.StringIO()
    csv.writer(out, lineterminator="\r\n").writerow([safe_cell(c) for c in cells])
    return out.getvalue()
