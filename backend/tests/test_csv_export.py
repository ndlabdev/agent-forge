"""Unit tests for safe CSV export (formula-injection guard + quoting)."""

from __future__ import annotations

from app.utils.csv_export import _sanitize_cell, rows_to_csv


class TestSanitizeCell:
    def test_neutralises_formula_prefixes(self):
        for danger in ("=1+1", "+1", "-1", "@SUM(A1)"):
            assert _sanitize_cell(danger).startswith("'")

    def test_neutralises_control_prefixes(self):
        assert _sanitize_cell("\t=evil").startswith("'")
        assert _sanitize_cell("\rfoo").startswith("'")

    def test_leaves_safe_text(self):
        assert _sanitize_cell("hello") == "hello"
        assert _sanitize_cell("agent-1") == "agent-1"

    def test_none_becomes_empty(self):
        assert _sanitize_cell(None) == ""

    def test_numbers_pass_through(self):
        assert _sanitize_cell(42) == "42"
        assert _sanitize_cell(3.14) == "3.14"


class TestRowsToCsv:
    def test_header_and_rows(self):
        out = rows_to_csv(["A", "B"], [[1, 2], [3, 4]])
        lines = out.strip().split("\n")
        assert lines[0] == "A,B"
        assert lines[1] == "1,2"

    def test_quotes_fields_with_commas(self):
        out = rows_to_csv(["Name"], [["Smith, John"]])
        assert '"Smith, John"' in out

    def test_injection_cell_prefixed(self):
        out = rows_to_csv(["x"], [["=cmd()"]])
        # The dangerous cell must be neutralised with a leading quote.
        assert "'=cmd()" in out

    def test_newline_in_cell_quoted(self):
        out = rows_to_csv(["x"], [["line1\nline2"]])
        assert '"line1\nline2"' in out
