"""Drop the A/B test tables — the feature was removed (docs/AB_TEST_PLAN.md).

The runs an A/B test made stay: they are ordinary runs with their own
billing records. Old attachment folders (uploads/<user>/ab_<id>) are
removed by cleanup_orphan_uploads.

Revision ID: wk1d2r3o4p5a
Revises: wj0a1u2t3o4r
Create Date: 2026-10-14

"""
import importlib.util
from pathlib import Path

from alembic import op

revision = "wk1d2r3o4p5a"
down_revision = "wj0a1u2t3o4r"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ab_test_runs")
    op.execute("DROP TABLE IF EXISTS ab_test_variants")
    op.execute("DROP TABLE IF EXISTS ab_tests")


def _migration(name: str):
    path = Path(__file__).with_name(name)
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def downgrade() -> None:
    # The empty tables come back as the two migrations that made them left
    # them; the rows don't.
    _migration("a1b2t3e4s5t6_add_ab_testing_tables.py").upgrade()
    _migration("b7c8d9e0f1g2_add_ab_test_task_attachments.py").upgrade()
