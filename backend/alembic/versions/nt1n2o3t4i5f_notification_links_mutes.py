"""Notifications: where each leads, kinds turned off, plain text
(docs/NOTIFICATIONS_PLAN.md N2, N5, N6; Q4).

- notifications.link: set by the place that made one when it knows better than
  its kind (an alert's incident, an MCP server, a prompt). Older ones get a
  link from their kind, agent and run when read (core/notify.link_for).
- users.notification_mutes: the kinds turned off in the app.
- Plain text: names and errors were HTML-escaped into titles and bodies (and a
  schedule's paused detail), so people read "Couldn&#x27;t". Those entities
  go back to their characters; "left.. Fix the cause" loses its extra period.

Revision ID: nt1n2o3t4i5f
Revises: al1i2n3c4d5t
Create Date: 2026-10-27

"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "nt1n2o3t4i5f"
down_revision = "al1i2n3c4d5t"
branch_labels = None
depends_on = None


def _unescape(col: str) -> str:
    # &amp; last, so "&amp;lt;" becomes "&lt;" (what was typed), not "<".
    return (f"replace(replace(replace(replace(replace({col}, '&#x27;', ''''), '&quot;', '\"'), "
            f"'&lt;', '<'), '&gt;', '>'), '&amp;', '&')")


def upgrade() -> None:
    op.add_column("notifications", sa.Column("link", sa.String(300), nullable=True))
    op.add_column("users", sa.Column("notification_mutes", postgresql.JSONB(), nullable=False,
                                     server_default=sa.text("'[]'::jsonb")))
    op.execute(f"""
        UPDATE notifications SET title = {_unescape('title')}, body = {_unescape('body')}
        WHERE title ~ '&(#x27|quot|lt|gt|amp);' OR body ~ '&(#x27|quot|lt|gt|amp);'
    """)
    op.execute(f"""
        UPDATE agent_schedules SET paused_detail = {_unescape('paused_detail')}
        WHERE paused_detail ~ '&(#x27|quot|lt|gt|amp);'
    """)
    op.execute("""
        UPDATE notifications SET body = replace(body, '.. Fix the cause', '. Fix the cause')
        WHERE event = 'schedule_paused' AND body LIKE '%.. Fix the cause%'
    """)


def downgrade() -> None:
    op.drop_column("users", "notification_mutes")
    op.drop_column("notifications", "link")
