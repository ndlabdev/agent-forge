"""One account per email address, whatever its letters' case: addresses are
kept in lower case (docs/ORG_PLAN.md §9.3 L3). Before, "Lan@x.com" and
"lan@x.com" could sign up as two accounts, and signing in needed the case typed
at sign-up.

Accounts whose addresses differ only in case are not merged here: the
migration stops and names them, for someone to decide which one stays.

Revision ID: oe3m4a5i6l7c
Revises: ok3e4y5o6r7g
Create Date: 2026-10-18

"""
import sqlalchemy as sa
from alembic import op

revision = "oe3m4a5i6l7c"
down_revision = "ok3e4y5o6r7g"
branch_labels = None
depends_on = None


def upgrade() -> None:
    clashes = op.get_bind().execute(sa.text(
        "SELECT lower(email) AS address, count(*) AS accounts FROM users "
        "GROUP BY lower(email) HAVING count(*) > 1")).all()
    if clashes:
        listed = ", ".join(f"{row.address} ({row.accounts} accounts)" for row in clashes)
        raise RuntimeError(f"Accounts whose email addresses differ only in case — decide which stays, then migrate: {listed}")
    op.execute("UPDATE users SET email = lower(email) WHERE email <> lower(email)")
    op.create_check_constraint("ck_users_email_lower", "users", "email = lower(email)")


def downgrade() -> None:
    op.drop_constraint("ck_users_email_lower", "users", type_="check")
