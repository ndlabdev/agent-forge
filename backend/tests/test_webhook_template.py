"""A trigger's JSON becomes the task through the webhook's template — plain
replacement, nothing evaluated or expanded twice."""

from app.core.webhooks import PAYLOAD_CHARS, TASK_LIMIT, render_task, task_for_trigger


def test_values_by_path_object_keys_and_list_indexes():
    payload = {"pr": {"title": "Fix", "labels": [{"name": "bug"}], "n": 3, "ok": True, "none": None}}
    assert render_task("{{payload.pr.title}}|{{ payload.pr.labels.0.name }}|{{payload.pr.n}}|{{payload.pr.ok}}|"
                       "[{{payload.pr.none}}]|[{{payload.pr.missing}}]|[{{payload.pr.labels.9}}]", payload) \
        == "Fix|bug|3|true|[]|[]|[]"


def test_the_whole_payload_and_a_non_string_value_are_json():
    assert render_task("{{payload}}", {"a": [1, "é"]}) == '{"a": [1, "é"]}'
    assert render_task("{{payload.a}}", {"a": {"b": 1}}) == '{"b": 1}'


def test_nothing_in_the_payload_is_expanded_again():
    payload = {"a": "{{payload.b}}", "b": "secret"}
    assert render_task("{{payload.a}}", payload) == "{{payload.b}}"


def test_lengths_are_bounded():
    assert len(render_task("{{payload}}", {"a": "x" * 50_000})) == PAYLOAD_CHARS
    assert len(render_task("{{payload.a}} " * 5, {"a": "x" * 8_000})) == TASK_LIMIT


def test_the_task_is_the_template_or_the_bodys_own_task():
    assert task_for_trigger({"task": "hi"}, None) == "hi"
    assert task_for_trigger({"task": "  "}, None) is None
    assert task_for_trigger(["not", "an", "object"], None) is None
    assert task_for_trigger({"task": "ignored", "x": 1}, "x={{payload.x}}") == "x=1"
    assert task_for_trigger({}, "{{payload.missing}}") is None  # nothing left to run
