"""Unit tests for eval scoring — deterministic assertions + judge JSON parsing."""

from __future__ import annotations

import pytest

from app.core import eval_scoring
from app.core.eval_scoring import _parse_judge, evaluate_deterministic


class TestDeterministic:
    def test_contains(self):
        assert evaluate_deterministic("contains", "world", "hello world")[0] is True
        assert evaluate_deterministic("contains", "xyz", "hello world")[0] is False

    def test_not_contains(self):
        assert evaluate_deterministic("not_contains", "xyz", "hello")[0] is True
        assert evaluate_deterministic("not_contains", "hello", "hello")[0] is False

    def test_equals_trim_caseinsensitive(self):
        assert evaluate_deterministic("equals", "  YES ", "yes")[0] is True
        assert evaluate_deterministic("equals", "no", "yes")[0] is False

    def test_regex(self):
        assert evaluate_deterministic("regex", r"\d{3}", "abc 123")[0] is True
        assert evaluate_deterministic("regex", r"^\d+$", "abc")[0] is False

    def test_regex_invalid_is_false(self):
        ok, detail = evaluate_deterministic("regex", "(", "abc")
        assert ok is False and "invalid regex" in detail

    def test_regex_too_long_blocked(self):
        ok, detail = evaluate_deterministic("regex", "a" * 600, "aaa")
        assert ok is False and "too long" in detail

    def test_unknown_type(self):
        assert evaluate_deterministic("magic", "x", "y")[0] is False


class TestJudgeParse:
    def test_clean_json(self):
        p, sc, r = _parse_judge('{"pass": true, "score": 0.9, "reasoning": "good"}')
        assert p is True and sc == 0.9 and r == "good"

    def test_json_with_fences_and_prose(self):
        p, sc, r = _parse_judge('Sure!\n```json\n{"pass": false, "score": 0.2, "reasoning": "off"}\n```')
        assert p is False and sc == 0.2

    def test_unparseable(self):
        p, sc, r = _parse_judge("totally not json")
        assert p is False and sc == 0.0 and "unparseable" in r

    def test_score_clamped(self):
        _, sc, _ = _parse_judge('{"pass": true, "score": 5}')
        assert sc == 1.0


@pytest.mark.asyncio
class TestJudge:
    async def test_judge_handles_llm_failure(self, monkeypatch):
        async def boom(**kwargs):
            raise RuntimeError("provider down")
        monkeypatch.setattr(eval_scoring.llm_router, "call_llm", boom)
        p, sc, r = await eval_scoring.judge("is it correct", "q", "a", model="m")
        assert p is False and sc == 0.0 and "failed" in r

    async def test_judge_parses_response(self, monkeypatch):
        class _Resp:
            text = '{"pass": true, "score": 0.8, "reasoning": "meets criteria"}'
        async def fake(**kwargs):
            return _Resp()
        monkeypatch.setattr(eval_scoring.llm_router, "call_llm", fake)
        p, sc, r = await eval_scoring.judge("c", "q", "a", model="m")
        assert p is True and sc == 0.8 and r == "meets criteria"
