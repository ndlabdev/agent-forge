"""The run tree marks runs of one parent that ran at the same time
(api/v1/runs._side_by_side): a coordinator's fan-out, a multi-step agent's
parallel step — with the time they took together and one after another."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.api.v1.runs import _side_by_side

T0 = datetime.now(timezone.utc) - timedelta(hours=1)  # runs still going end "now"


def _run(id_, parent, start, end, created=None):
    return SimpleNamespace(id=id_, parent_run_id=parent, created_at=created or T0 + timedelta(seconds=start),
                           started_at=T0 + timedelta(seconds=start) if start is not None else None,
                           completed_at=T0 + timedelta(seconds=end) if end is not None else None)


def _nodes(rows):
    return [{"id": r.id, "parallel_group": None} for r in rows]


def test_overlapping_siblings_form_a_group_with_their_wall_and_summed_time():
    rows = [_run("root", None, 0, 10), _run("a", "root", 1, 3), _run("b", "root", 1.2, 4), _run("c", "root", 1.1, 2.5),
            _run("later", "root", 6, 8)]
    nodes = _nodes(rows)
    groups = _side_by_side(rows, nodes)
    assert len(groups) == 1
    g = groups[0]
    assert sorted(g["run_ids"]) == ["a", "b", "c"] and g["wall_ms"] == 3000 and g["sum_ms"] == 6200
    marks = {n["id"]: n["parallel_group"] for n in nodes}
    assert marks["a"] == marks["b"] == marks["c"] == g["id"] and marks["later"] is None and marks["root"] is None


def test_one_after_another_is_no_group_and_parents_are_kept_apart():
    rows = [_run("root", None, 0, 20), _run("a", "root", 1, 2), _run("b", "root", 2, 3),
            _run("x", "a", 1.1, 1.8), _run("y", "b", 1.2, 1.9)]  # different parents overlap: not a group
    assert _side_by_side(rows, _nodes(rows)) == []


def test_a_run_still_going_counts_until_now_and_marks_the_group_running():
    rows = [_run("root", None, 0, None), _run("a", "root", 1, None), _run("b", "root", 2, 3)]
    (g,) = _side_by_side(rows, _nodes(rows))
    assert g["running"] is True and set(g["run_ids"]) == {"a", "b"}
