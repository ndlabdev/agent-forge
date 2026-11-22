"""Regression: scheduled report / digest builders must not reference names
that only exist in another function's scope.

_send_reports used `escape(...)` (imported locally in _send_email_digests,
not here), so every weekly/monthly report with per-agent rows raised
NameError — swallowed by the task's `except Exception` and only logged.
"""

from __future__ import annotations

import builtins
import types

import pytest

from app.workers import tasks


def _global_names(code: types.CodeType) -> set[str]:
    """Names a function (incl. nested comprehensions / lambdas) looks up globally."""
    names = set(code.co_names)
    for const in code.co_consts:
        if isinstance(const, types.CodeType):
            names |= _global_names(const)
    return names


def _local_names(code: types.CodeType) -> set[str]:
    names = set(code.co_varnames) | set(code.co_cellvars) | set(code.co_freevars)
    for const in code.co_consts:
        if isinstance(const, types.CodeType):
            names |= _local_names(const)
    return names


@pytest.mark.parametrize("func", [tasks.reports._send_reports, tasks.reports._send_email_digests])
def test_html_helpers_resolve(func):
    code = func.__code__
    module_names = set(func.__globals__) | set(dir(builtins))  # the function's own module
    local = _local_names(code)
    # Only escape helpers are checked: co_names also holds attribute names
    # (e.g. `.email`), which are not global lookups.
    for helper in ("escape", "html_escape"):
        if helper in _global_names(code):
            assert helper in module_names or helper in local, f"{func.__name__} uses undefined {helper}"
