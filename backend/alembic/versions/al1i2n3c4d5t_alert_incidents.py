"""Alert incidents (docs/ALERTS_PLAN.md A2, A5, A7, A8; Q2).

A rule now opens an incident when its condition begins to hold, may remind
while it lasts, and says when it ends — instead of one alert per cooldown for
as long as it holds. Rules gain their space (org_id, from their agent), a
minimum number of runs for a rate, a reminder interval, a "tell me when it's
over" switch, a snooze, and where they stand (state, last value, last check).

The alerts sent before (Q2: kept, not deleted) are put together into the
incidents they were part of: a rule's alerts less than twice its cooldown
apart (plus a check's slack) are one incident, which began with the first and
is taken as over with the last; its first alert is "started", the rest are
reminders. These incidents say {"migrated": true}.

Revision ID: al1i2n3c4d5t
Revises: ac2d3e4l5n6w
Create Date: 2026-10-27

"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "al1i2n3c4d5t"
down_revision = "ac2d3e4l5n6w"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("alert_rules", sa.Column("org_id", sa.String(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True))
    op.add_column("alert_rules", sa.Column("min_runs", sa.Integer(), nullable=False, server_default="5"))
    op.add_column("alert_rules", sa.Column("remind_minutes", sa.Integer(), nullable=True, server_default="1440"))
    op.add_column("alert_rules", sa.Column("notify_resolved", sa.Boolean(), nullable=False, server_default="true"))
    op.add_column("alert_rules", sa.Column("muted_until", sa.TIMESTAMP(timezone=True), nullable=True))
    op.add_column("alert_rules", sa.Column("state", sa.String(10), nullable=False, server_default="quiet"))
    op.add_column("alert_rules", sa.Column("last_value", sa.Float(), nullable=True))
    op.add_column("alert_rules", sa.Column("last_checked_at", sa.TIMESTAMP(timezone=True), nullable=True))
    op.create_index("idx_alert_rules_user_org", "alert_rules", ["user_id", "org_id"])
    op.execute("UPDATE alert_rules r SET org_id = a.org_id FROM agents a WHERE a.id = r.agent_id")

    op.create_table(
        "alert_incidents",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("rule_id", sa.String(), sa.ForeignKey("alert_rules.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True),
        sa.Column("agent_id", sa.String(), sa.ForeignKey("agents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("started_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("ended_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("value", sa.Float(), nullable=False),
        sa.Column("peak", sa.Float(), nullable=False),
        sa.Column("context", postgresql.JSONB(), nullable=True),
        sa.Column("muted", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("reminders", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_notified_at", sa.TIMESTAMP(timezone=True), nullable=True),
    )
    op.create_index("idx_alert_incidents_user_started", "alert_incidents", ["user_id", "started_at"])
    op.execute("""
        CREATE UNIQUE INDEX uq_alert_incidents_open ON alert_incidents (rule_id, coalesce(agent_id, ''))
        WHERE ended_at IS NULL
    """)

    op.add_column("alert_events", sa.Column("kind", sa.String(10), nullable=False, server_default="started"))
    op.add_column("alert_events", sa.Column("incident_id", sa.String(),
                                            sa.ForeignKey("alert_incidents.id", ondelete="CASCADE"), nullable=True))
    op.create_index("idx_alert_events_incident", "alert_events", ["incident_id"])

    # Q2: the alerts sent so far, put together into incidents.
    op.execute("""
        CREATE TEMP TABLE _alert_ev ON COMMIT DROP AS
        SELECT id, rule_id, agent_id, created_at, metric_value, message,
               sum(brk) OVER (PARTITION BY rule_id ORDER BY created_at, id) AS grp,
               row_number() OVER (PARTITION BY rule_id ORDER BY created_at, id) AS seq
        FROM (
            SELECT e.*, CASE WHEN e.created_at - lag(e.created_at) OVER (PARTITION BY e.rule_id ORDER BY e.created_at, e.id)
                             <= (2 * r.cooldown_minutes + 10) * interval '1 minute' THEN 0 ELSE 1 END AS brk
            FROM alert_events e JOIN alert_rules r ON r.id = e.rule_id
        ) x
    """)
    op.execute("""
        CREATE TEMP TABLE _alert_inc ON COMMIT DROP AS
        SELECT gen_random_uuid()::text AS id, rule_id, grp, min(seq) AS first_seq
        FROM _alert_ev GROUP BY rule_id, grp
    """)
    op.execute("""
        INSERT INTO alert_incidents (id, rule_id, user_id, org_id, agent_id, started_at, ended_at, value, peak,
                                     context, muted, reminders, last_notified_at)
        SELECT i.id, i.rule_id, r.user_id, r.org_id, (array_agg(e.agent_id ORDER BY e.created_at))[1],
               min(e.created_at), max(e.created_at),
               (array_agg(e.metric_value ORDER BY e.created_at DESC))[1], max(e.metric_value),
               jsonb_build_object('migrated', true, 'message', (array_agg(e.message ORDER BY e.created_at))[1]),
               false, count(*) - 1, max(e.created_at)
        FROM _alert_inc i
        JOIN _alert_ev e ON e.rule_id = i.rule_id AND e.grp = i.grp
        JOIN alert_rules r ON r.id = i.rule_id
        GROUP BY i.id, i.rule_id, r.user_id, r.org_id
    """)
    op.execute("""
        UPDATE alert_events a SET incident_id = i.id,
               kind = CASE WHEN e.seq = i.first_seq THEN 'started' ELSE 'reminder' END
        FROM _alert_ev e JOIN _alert_inc i ON i.rule_id = e.rule_id AND i.grp = e.grp
        WHERE a.id = e.id
    """)


def downgrade() -> None:
    op.drop_index("idx_alert_events_incident", table_name="alert_events")
    op.drop_column("alert_events", "incident_id")
    op.drop_column("alert_events", "kind")
    op.drop_table("alert_incidents")
    op.drop_index("idx_alert_rules_user_org", table_name="alert_rules")
    for col in ("last_checked_at", "last_value", "state", "muted_until", "notify_resolved", "remind_minutes",
                "min_runs", "org_id"):
        op.drop_column("alert_rules", col)
