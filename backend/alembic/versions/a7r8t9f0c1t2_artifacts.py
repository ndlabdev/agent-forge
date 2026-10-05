"""Artifacts: the artifacts table and the create_artifact / update_artifact tools.

Revision ID: a7r8t9f0c1t2
Revises: i1n2t3e4r5o6
Create Date: 2026-10-05
"""
import json
import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "a7r8t9f0c1t2"
down_revision = "i1n2t3e4r5o6"
branch_labels = None
depends_on = None

_CREATE_DESCRIPTION = "Show a result as a visual artifact the user can view, download and ask you to change: a chart, a table, a diagram, a document, or an interactive HTML page. Use it when a visual makes the answer clearer — comparisons, trends, breakdowns, processes — not for short answers.\nData accuracy: use only numbers that appear in this conversation or your tool results, copied exactly. Compute derived numbers (totals, averages, shares, growth) with code_execute first, then use its output. Every number is checked against this run's sources and the user sees which ones weren't found. Cite the sources the data came from.\nGive only the field for the chosen type (chart / table / code / markdown / html). To change an artifact made earlier (another chart kind, corrected values), use update_artifact instead of making a new one. Afterwards, mention the artifact briefly in your answer; don't repeat all its data."
_UPDATE_DESCRIPTION = "Change an artifact made earlier (in this run or an earlier turn of this chat) — e.g. switch the chart kind, fix values, add a series or a column. Give its artifact_id and the complete new content of the same type (it replaces the previous version; the history is kept). To show data as another type (a table as a chart), use create_artifact. The same data-accuracy rules as create_artifact apply.\nEarlier answers in this chat end with a platform note, [Already shown with this answer: …], listing the artifacts they made and their ids. Those are done — don't make them again unless asked, and never write such a note yourself."
_CREATE_SCHEMA = json.loads('{"type": "object", "properties": {"type": {"type": "string", "enum": ["chart", "table", "diagram", "document", "html"], "description": "chart \\u00b7 table \\u00b7 diagram (Mermaid) \\u00b7 document (Markdown) \\u00b7 html (self-contained page)."}, "title": {"type": "string", "maxLength": 200, "description": "Short, specific title."}, "chart": {"type": "object", "description": "For type=chart.", "properties": {"kind": {"type": "string", "enum": ["bar", "line", "area", "donut"]}, "labels": {"type": "array", "items": {"type": "string"}, "description": "Categories or x values, in display order."}, "series": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "values": {"type": "array", "items": {"type": "number"}, "description": "One number per label, as found in the sources."}}, "required": ["name", "values"]}}, "unit": {"type": "string", "description": "Unit of the values, e.g. %, USD, million VND."}, "x_label": {"type": "string"}, "y_label": {"type": "string"}, "stacked": {"type": "boolean"}}, "required": ["kind", "labels", "series"]}, "table": {"type": "object", "description": "For type=table.", "properties": {"columns": {"type": "array", "items": {"type": "object", "properties": {"label": {"type": "string"}, "type": {"type": "string", "enum": ["text", "number", "percent", "currency", "date"]}, "unit": {"type": "string"}}, "required": ["label"]}}, "rows": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}, "description": "One array of cell strings per row, same length as columns."}}, "required": ["columns", "rows"]}, "code": {"type": "string", "description": "For type=diagram: Mermaid source (flowchart, sequence, gantt, ...)."}, "markdown": {"type": "string", "description": "For type=document."}, "html": {"type": "string", "description": "For type=html: one self-contained page (inline CSS/JS). It runs isolated with no network \\u2014 no external scripts, fonts, images or API calls."}, "sources": {"type": "array", "items": {"type": "string"}, "description": "Ids of the sources the data came from, e.g. [\\"S1\\", \\"S3\\"]."}}, "required": ["type", "title"]}')
_UPDATE_SCHEMA = json.loads('{"type": "object", "properties": {"artifact_id": {"type": "string", "description": "Id of the artifact to change."}, "type": {"type": "string", "enum": ["chart", "table", "diagram", "document", "html"], "description": "chart \\u00b7 table \\u00b7 diagram (Mermaid) \\u00b7 document (Markdown) \\u00b7 html (self-contained page)."}, "title": {"type": "string", "maxLength": 200, "description": "Short, specific title."}, "chart": {"type": "object", "description": "For type=chart.", "properties": {"kind": {"type": "string", "enum": ["bar", "line", "area", "donut"]}, "labels": {"type": "array", "items": {"type": "string"}, "description": "Categories or x values, in display order."}, "series": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "values": {"type": "array", "items": {"type": "number"}, "description": "One number per label, as found in the sources."}}, "required": ["name", "values"]}}, "unit": {"type": "string", "description": "Unit of the values, e.g. %, USD, million VND."}, "x_label": {"type": "string"}, "y_label": {"type": "string"}, "stacked": {"type": "boolean"}}, "required": ["kind", "labels", "series"]}, "table": {"type": "object", "description": "For type=table.", "properties": {"columns": {"type": "array", "items": {"type": "object", "properties": {"label": {"type": "string"}, "type": {"type": "string", "enum": ["text", "number", "percent", "currency", "date"]}, "unit": {"type": "string"}}, "required": ["label"]}}, "rows": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}, "description": "One array of cell strings per row, same length as columns."}}, "required": ["columns", "rows"]}, "code": {"type": "string", "description": "For type=diagram: Mermaid source (flowchart, sequence, gantt, ...)."}, "markdown": {"type": "string", "description": "For type=document."}, "html": {"type": "string", "description": "For type=html: one self-contained page (inline CSS/JS). It runs isolated with no network \\u2014 no external scripts, fonts, images or API calls."}, "sources": {"type": "array", "items": {"type": "string"}, "description": "Ids of the sources the data came from, e.g. [\\"S1\\", \\"S3\\"]."}}, "required": ["artifact_id", "type"]}')


def upgrade() -> None:
    op.create_table(
        "artifacts",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("root_id", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("run_id", sa.String(), sa.ForeignKey("runs.id", ondelete="CASCADE"), nullable=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agent_id", sa.String(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("type", sa.String(20), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("spec", postgresql.JSONB(), nullable=False),
        sa.Column("data_check", postgresql.JSONB(), nullable=True),
        sa.Column("warnings", postgresql.JSONB(), nullable=True),
        sa.Column("sources", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("idx_artifacts_run", "artifacts", ["run_id", "created_at"])
    op.create_index("idx_artifacts_root", "artifacts", ["root_id", "version"], unique=True)
    op.create_index("idx_artifacts_user", "artifacts", ["user_id", "created_at"])

    insert = sa.text(
        "INSERT INTO tools (id, name, display_name, description, input_schema, category, sort_order, is_active, config) "
        "VALUES (:id, :name, :display, :d, CAST(:s AS jsonb), 'data', :sort, true, '{}'::jsonb) "
        "ON CONFLICT (name) DO NOTHING"
    )
    bind = op.get_bind()
    for name, display, d, s, sort in (
        ("create_artifact", "Create Artifact", _CREATE_DESCRIPTION, _CREATE_SCHEMA, 10),
        ("update_artifact", "Update Artifact", _UPDATE_DESCRIPTION, _UPDATE_SCHEMA, 11),
    ):
        bind.execute(insert, {"id": str(uuid.uuid4()), "name": name, "display": display, "d": d,
                              "s": json.dumps(s), "sort": sort})


def downgrade() -> None:
    op.get_bind().execute(sa.text("DELETE FROM tools WHERE name IN ('create_artifact', 'update_artifact')"))
    op.drop_table("artifacts")
