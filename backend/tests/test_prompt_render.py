"""Unit tests for the prompt_render service.

Pure-logic tests — no DB. The render path is on the engine hot path so the
constraints here matter (no SSTI, no recursive expansion, required vars
enforced, size caps respected).
"""

from __future__ import annotations

import pytest

from app.services.prompt_render import (
    PromptRenderError,
    contains_secret_reference,
    content_hash,
    estimate_tokens,
    extract_placeholders,
    render_prompt,
)


class TestRender:
    def test_substitutes_declared_variables(self):
        out = render_prompt(
            "Hello {{name}}, topic is {{topic}}.",
            [{"name": "name", "required": True}, {"name": "topic", "default": "AI"}],
            {"name": "Alice"},
        )
        assert out == "Hello Alice, topic is AI."

    def test_no_recursive_expansion(self):
        """A variable value containing {{x}} must NOT be re-substituted."""
        out = render_prompt(
            "start {{a}} end",
            [{"name": "a", "default": "{{b}} literal"}],
            {},
        )
        assert out == "start {{b}} literal end"

    def test_empty_string_when_optional_missing(self):
        out = render_prompt(
            "[{{opt}}]",
            [{"name": "opt", "required": False}],
            {},
        )
        assert out == "[]"

    def test_unicode_passthrough(self):
        out = render_prompt(
            "Xin chào {{name}}",
            [{"name": "name", "required": True}],
            {"name": "Việt Nam"},
        )
        assert out == "Xin chào Việt Nam"

    def test_no_variables_returns_content_as_is(self):
        out = render_prompt("Plain text with no vars.", [], {})
        assert out == "Plain text with no vars."

    def test_whitespace_in_placeholder_allowed(self):
        out = render_prompt(
            "{{ x }} and {{y}}",
            [{"name": "x", "default": "1"}, {"name": "y", "default": "2"}],
            {},
        )
        assert out == "1 and 2"


class TestRenderErrors:
    def test_unknown_supplied_variable_raises(self):
        with pytest.raises(PromptRenderError) as exc:
            render_prompt("hi", [{"name": "a", "default": ""}], {"b": "x"})
        assert exc.value.code == "UNKNOWN_VARIABLES"

    def test_missing_required_variable_raises(self):
        with pytest.raises(PromptRenderError) as exc:
            render_prompt("{{x}}", [{"name": "x", "required": True}], {})
        assert exc.value.code == "MISSING_REQUIRED_VARIABLE"

    def test_undeclared_placeholder_raises(self):
        with pytest.raises(PromptRenderError) as exc:
            render_prompt("{{ghost}}", [], {})
        assert exc.value.code == "UNDECLARED_PLACEHOLDER"

    def test_value_length_capped(self):
        with pytest.raises(PromptRenderError) as exc:
            render_prompt(
                "{{x}}",
                [{"name": "x"}],
                {"x": "a" * 6000},
            )
        assert exc.value.code == "VALUE_TOO_LONG"

    def test_jinja_style_expression_is_literal(self):
        """``{{ x.upper() }}`` would be SSTI in Jinja. The strict regex doesn't
        match expressions, so the placeholder text passes through untouched —
        no code execution, no exception. That's the design.
        """
        out = render_prompt("Hello {{ x.upper() }}", [{"name": "x", "default": ""}], {})
        assert out == "Hello {{ x.upper() }}"
        assert "X" not in out  # confirm no upper() invocation


class TestExtract:
    def test_extracts_unique_ordered(self):
        names = extract_placeholders("{{a}} {{b}} {{a}} {{c}}")
        assert names == ["a", "b", "c"]

    def test_returns_empty_when_no_placeholders(self):
        assert extract_placeholders("plain text") == []


class TestSecurity:
    def test_detects_secret_reference(self):
        assert contains_secret_reference("Use {{SECRET_API_KEY}}") is True
        assert contains_secret_reference("Use {{secret_lowercase_ok}}") is True  # SECRET_ uppercase only
        assert contains_secret_reference("No refs here") is False

    def test_secret_check_is_case_insensitive(self):
        assert contains_secret_reference("{{Secret_Mixed}}") is True


class TestHashing:
    def test_hash_is_deterministic(self):
        assert content_hash("abc") == content_hash("abc")

    def test_hash_differs_for_different_content(self):
        assert content_hash("abc") != content_hash("abd")

    def test_hash_is_sha256_hex_length(self):
        assert len(content_hash("anything")) == 64


class TestTokenEstimation:
    def test_short_text_at_least_one_token(self):
        assert estimate_tokens("hi") >= 1

    def test_scales_with_length(self):
        small = estimate_tokens("a" * 100)
        large = estimate_tokens("a" * 1000)
        assert large > small * 5  # ~10x chars → ~10x tokens, allow slack


class TestHashAcrossVariableTypes:
    def test_old_and_new_variable_shapes_hash_the_same(self):
        old = [{"name": "x", "required": True, "default": None, "description": None}]
        new = [{"name": "x", "required": True, "default": None, "description": None,
                "type": "text", "options": None, "example": None}]
        assert content_hash("Hi {{x}}", old) == content_hash("Hi {{x}}", new)

    def test_a_type_change_is_a_change(self):
        a = [{"name": "x", "type": "text"}]
        b = [{"name": "x", "type": "long_text"}]
        assert content_hash("Hi {{x}}", a) != content_hash("Hi {{x}}", b)


class TestChoice:
    SPEC = [{"name": "tone", "type": "choice", "options": ["friendly", "formal"], "required": True}]

    def test_a_choice_must_be_one_of_its_options(self):
        assert render_prompt("{{tone}}", self.SPEC, {"tone": "formal"}) == "formal"
        with pytest.raises(PromptRenderError) as e:
            render_prompt("{{tone}}", self.SPEC, {"tone": "rude"})
        assert (e.value.code, e.value.variable) == ("VALUE_NOT_AN_OPTION", "tone")
