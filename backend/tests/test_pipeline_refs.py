"""How steps refer to each other and how a step's condition is judged
(core/pipeline_refs.py) — pure functions."""

import pytest

from app.core import pipeline_refs as refs

IDS = {1: "aaaa1111", 2: "bbbb2222", 3: "cccc3333"}


def _ctx(**extra):
    base = dict(
        input="IN", number_of_id={v: k for k, v in IDS.items()},
        results={1: "one", 2: "joined", 3: "three"}, outputs={1: {"category": "Billing", "urgent": True, "n": 3}},
        branches={2: ["left", "right"]}, previous="PREV",
    )
    return refs.Context(**{**base, **extra})


def test_numbers_become_ids_and_everything_else_is_left_alone():
    text = "A {{input}} B {{step_1.result}} C {{ step_2.2.result }} D {{step_1.output.category}} E {{name}} F {{previous}}"
    assert refs.to_ids(text, IDS) == (
        "A {{input}} B {{step:aaaa1111.result}} C {{step:bbbb2222.2.result}} "
        "D {{step:aaaa1111.output.category}} E {{name}} F {{previous}}")
    # Already by id: unchanged, whatever the numbers are now.
    assert refs.to_ids("{{step:bbbb2222.result}}", {1: "bbbb2222"}) == "{{step:bbbb2222.result}}"
    with pytest.raises(refs.RefError, match="step 9, which doesn't exist"):
        refs.to_ids("{{step_9.result}}", IDS)


@pytest.mark.parametrize("text", ["{{step_1}}", "{{step:aaaa1111}}", "{{steps.1.result}}", "{{ input.x }}", "{{step_1.outputs.x}}",
                                  "{{step:AAAA1111.result}}", "{{step_1.result.extra}}", "{ {input} }", "{{}}"])
def test_what_is_not_a_reference_is_just_text(text):
    assert refs.refs_in(text) == [] and refs.resolve(text, _ctx()) == text


def test_references_are_filled_in_by_id_or_by_number():
    filled = refs.resolve(
        "{{input}}|{{previous}}|{{step:aaaa1111.result}}|{{step_3.result}}|{{step:bbbb2222.2.result}}|"
        "{{step:aaaa1111.output.category}}|{{step:aaaa1111.output.urgent}}|{{step:aaaa1111.output.n}}", _ctx())
    assert filled == "IN|PREV|one|three|right|Billing|true|3"
    # Nothing to give: a step that is gone, an agent or a field that isn't there.
    assert refs.resolve("[{{step:zzzz9999.result}}][{{step:bbbb2222.5.result}}][{{step:aaaa1111.output.nope}}]", _ctx()) == "[][][]"


def test_a_value_is_never_filled_in_again():
    ctx = _ctx(results={1: "see {{input}} and {{step:cccc3333.result}}", 3: "SECRET"}, input="{{step:cccc3333.result}}")
    assert refs.resolve("{{step:aaaa1111.result}} / {{input}}", ctx) == \
        "see {{input}} and {{step:cccc3333.result}} / {{step:cccc3333.result}}"


def test_a_long_result_is_shortened_for_a_task_and_whole_for_a_condition():
    long = "x" * 120
    assert refs.resolve("{{step:aaaa1111.result}}", _ctx(results={1: long}, clip=100)).startswith("x" * 100 + "\n\n[… shortened: 20")
    assert refs.value_of(refs.parse("step:aaaa1111.result"), _ctx(results={1: long})) == long


@pytest.mark.parametrize("operator, actual, expected, holds", [
    ("is", "YES.", "yes", True), ("is", '  "Billing"  ', "billing", True), ("is", "Yes, it is", "yes", False),
    ("is", "billing\n", "Billing!", True), ("is", "Hóa   đơn", "hóa đơn", True), ("is", "", "", True),
    ("is_not", "tech", "billing", True), ("is_not", "Billing.", "billing", False),
    ("contains", "It was Approved!", "approved", True), ("contains", "it is disapproved", "approved", False),
    ("contains", "reapproved", "approved", False), ("contains", "đã duyệt xong", "duyệt", True),
    ("contains", "needs a human review", "human  review", True), ("contains", "anything", "", False),
    ("contains", "cost is $5 (approx.)", "$5 (approx.)", True), ("contains", "aaaaaaaaaaaaaaaaaaaaaaaa!", "(a+)+$", False),
    ("not_contains", "all good", "error", True), ("not_contains", "an error occurred", "error", False),
    ("has_result", "  x ", "", True), ("has_result", " \n ", "", False),
    ("no_result", "", "", True), ("no_result", "x", "", False),
    ("regex_match", "abc", "a.c", False), ("nonsense", "x", "x", False),
])
def test_conditions(operator, actual, expected, holds):
    assert refs.evaluate(operator, actual, expected) is holds


def test_the_limit_of_matching_words_is_known():
    """ "not approved" still contains the word "approved": matching words can't
    read meaning. A condition that must be right reads a field of a structured answer."""
    assert refs.evaluate("contains", "The answer is not approved.", "approved") is True
    assert refs.evaluate("is", refs.value_of(refs.parse("step:aaaa1111.output.category"), _ctx()), "billing") is True
