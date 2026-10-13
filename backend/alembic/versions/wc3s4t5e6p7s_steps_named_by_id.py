"""Steps name each other by id; a rejection can carry a note.

agents.pipeline — every stored step gets an id (fixed for the life of the
step) and is renumbered by its place; what refers to a step by number —
{{step_2.result}} in a task, on_reject_step on an approval — refers to it by
id; on_error "skip" is spelled "continue". The copy of the steps each finished
run keeps (runs.pipeline) is history and is left as it is.

Stops if a step of the kind that no longer exists (a condition) is stored, or
if a multi-step run is still open — neither is expected.

approval_requests.comment (what the reviewer wrote when rejecting) and
approval_requests.reminded_at (the "still waiting" reminder, sent once).

Revision ID: wc3s4t5e6p7s
Revises: wb2r3u4n5n6g
Create Date: 2026-10-13
"""
import json
import re
import secrets

from alembic import op
import sqlalchemy as sa


revision = "wc3s4t5e6p7s"
down_revision = "wb2r3u4n5n6g"
branch_labels = None
depends_on = None

_BY_NUMBER = re.compile(r"\{\{\s*step_(\d{1,3})((?:\.\d{1,2})?\.(?:result|output\.[A-Za-z_]\w{0,63}))\s*\}\}")


def _by_id(text, id_of_number):
    def swap(m):
        step_id = id_of_number.get(int(m.group(1)))
        return m.group(0) if step_id is None else "{{step:" + step_id + m.group(2) + "}}"
    return _BY_NUMBER.sub(swap, text) if isinstance(text, str) else text


def convert(steps):
    """The stored steps of one agent in the new form (the same list if already converted)."""
    if not isinstance(steps, list) or all(isinstance(s, dict) and s.get("id") for s in steps):
        return steps
    numbers = [s.get("step_number") for s in steps]
    numbered = all(isinstance(n, int) for n in numbers) and len(set(numbers)) == len(steps)
    for step in steps:
        step.setdefault("id", secrets.token_hex(4))
    id_of_number = {(numbers[i] if numbered else i + 1): step["id"] for i, step in enumerate(steps)}
    for position, step in enumerate(steps):
        step["step_number"] = position + 1
        step.setdefault("step_type", "agent")
        if step.get("on_error") == "skip":
            step["on_error"] = "continue"
        if "task_template" in step:
            step["task_template"] = _by_id(step["task_template"], id_of_number)
        for branch in step.get("branches") or []:
            branch["task_template"] = _by_id(branch.get("task_template"), id_of_number)
        approval = step.get("approval")
        if isinstance(approval, dict):
            approval["message_template"] = _by_id(approval.get("message_template") or "", id_of_number)
            back = approval.pop("on_reject_step", None)
            if back is not None and not approval.get("on_reject"):
                approval["on_reject"] = id_of_number.get(back)
    return steps


def upgrade() -> None:
    conn = op.get_bind()
    op.add_column("approval_requests", sa.Column("comment", sa.Text(), nullable=True))
    op.add_column("approval_requests", sa.Column("reminded_at", sa.TIMESTAMP(timezone=True), nullable=True))

    open_runs = conn.execute(sa.text(
        "SELECT count(*) FROM runs WHERE mode = 'pipeline' AND status IN ('pending', 'running', 'waiting_approval')"
    )).scalar()
    if open_runs:
        raise RuntimeError(f"{open_runs} multi-step run(s) are still open: let them finish (or expire) first")

    rows = conn.execute(sa.text("SELECT id, pipeline FROM agents WHERE pipeline IS NOT NULL")).fetchall()
    for agent_id, steps in rows:
        if isinstance(steps, str):
            steps = json.loads(steps)
        if any(isinstance(s, dict) and s.get("step_type") == "condition" for s in steps or []):
            raise RuntimeError(f"agent {agent_id} has a condition step, which no longer exists: "
                               "replace it with \"when\" on the steps it chose between")
        converted = convert(steps)
        conn.execute(sa.text("UPDATE agents SET pipeline = CAST(:steps AS jsonb) WHERE id = :id"),
                     {"steps": json.dumps(converted), "id": agent_id})
    # The same for the steps kept with each saved version of an agent.
    rows = conn.execute(sa.text("SELECT id, pipeline FROM agent_versions WHERE pipeline IS NOT NULL")).fetchall()
    for version_id, steps in rows:
        if isinstance(steps, str):
            steps = json.loads(steps)
        if any(isinstance(s, dict) and s.get("step_type") == "condition" for s in steps or []):
            continue  # history: left as it was written
        conn.execute(sa.text("UPDATE agent_versions SET pipeline = CAST(:steps AS jsonb) WHERE id = :id"),
                     {"steps": json.dumps(convert(steps)), "id": version_id})


def downgrade() -> None:
    # Steps keep their ids (code that doesn't know them ignores them); only the columns go.
    op.drop_column("approval_requests", "reminded_at")
    op.drop_column("approval_requests", "comment")
