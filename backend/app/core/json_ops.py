"""JSON operators that read the same on Postgres (the app) and SQLite (some tests).

``array_has(col, value)``: the JSON array *col* holds the string *value* —
on Postgres ``col ? value`` (served by a GIN index on the column), on
SQLite a ``json_each`` lookup.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.expression import FunctionElement
from sqlalchemy.types import Boolean


class array_has(FunctionElement):  # noqa: N801 — reads as a SQL function
    type = Boolean()
    inherit_cache = True
    name = "array_has"


@compiles(array_has, "postgresql")
def _pg(element: array_has, compiler: Any, **kw: Any) -> str:
    col, value = list(element.clauses)
    return f"({compiler.process(col, **kw)} ? {compiler.process(value, **kw)})"


@compiles(array_has, "sqlite")
def _sqlite(element: array_has, compiler: Any, **kw: Any) -> str:
    col, value = list(element.clauses)
    return (f"EXISTS (SELECT 1 FROM json_each({compiler.process(col, **kw)}) "
            f"WHERE json_each.value = {compiler.process(value, **kw)})")
