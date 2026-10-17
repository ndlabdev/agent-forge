"""Tell whoever added an organization's secrets what changed (docs/ORG_PLAN.md O0).

Until now a secret added while an organization was selected became the
organization's without asking, and any agent of its members — personal ones
too — could use it. From now on an organization's secrets are used only by
its agents. Someone whose personal agents relied on one is told, once, how to
take it back (Settings → Secrets → "Make personal"). Data only: no schema
change, and nothing is moved for them.

Revision ID: os0r1g2s3c4p
Revises: wr1a2t3i4n5g
Create Date: 2026-10-17

"""
from alembic import op

revision = "os0r1g2s3c4p"
down_revision = "wr1a2t3i4n5g"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        INSERT INTO notifications (id, user_id, event, title, body, is_read, created_at)
        SELECT gen_random_uuid()::text, s.user_id, 'org_secrets_scope',
               'Organization secrets are now used only by its agents',
               'You added ' || count(*) || ' secret(s) while ' || max(o.name) || ' was selected: '
               || string_agg(s.name, ', ' ORDER BY s.name)
               || '. They belong to the organization, so from now on only its agents use them — '
               || 'your personal agents no longer can. If one is really yours, open Settings → Secrets '
               || 'and choose "Make personal" (owner or admin of the organization).',
               false, now()
        FROM secrets s
        JOIN organizations o ON o.id = s.org_id AND o.is_active
        JOIN org_members m ON m.org_id = s.org_id AND m.user_id = s.user_id
        GROUP BY s.user_id, s.org_id
    """)


def downgrade() -> None:
    op.execute("DELETE FROM notifications WHERE event = 'org_secrets_scope'")
