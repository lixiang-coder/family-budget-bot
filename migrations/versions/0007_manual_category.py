"""A category set by hand, apart from the automatic one

transactions.category_id is what the rules gave; manual_category_id is what the user
chose for this one transaction, and it wins. Existing rows start without one (#109).

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-28
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE budget.transactions ADD COLUMN manual_category_id integer "
        "CONSTRAINT transactions_manual_category_id_fkey REFERENCES budget.categories(id)"
    )


def downgrade() -> None:
    # Keep the category the user sees.
    op.execute("UPDATE budget.transactions SET category_id = manual_category_id WHERE manual_category_id IS NOT NULL")
    op.execute("ALTER TABLE budget.transactions DROP COLUMN manual_category_id")
