"""Subcategories for kids' activities, medicine and parking

The seed only runs on an empty database, so existing ones get the new rows here (#107).
Transactions and merchant rules are not changed.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-28
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # On an empty database there are no parents yet: nothing is added, the seed does it.
    op.execute(
        """
        INSERT INTO budget.categories (id, name, parent_id)
        SELECT new.id, new.name::jsonb, new.parent_id
        FROM (VALUES
            (45, '{"en": "Activities & Clubs", "ru": "Кружки и занятия"}', 6),
            (46, '{"en": "Medicine & Pharmacy", "ru": "Медицина и аптека"}', 7),
            (47, '{"en": "Parking & Tolls", "ru": "Парковки и платные дороги"}', 5)
        ) AS new (id, name, parent_id)
        JOIN budget.categories parent ON parent.id = new.parent_id
        """
    )
    op.execute("SELECT setval('budget.categories_id_seq', (SELECT max(id) FROM budget.categories))")


def downgrade() -> None:
    # What already uses a new subcategory goes back to the one it was split from.
    for new, old in ((45, 30), (46, 32), (47, 26)):
        op.execute(f"UPDATE budget.transactions SET category_id = {old} WHERE category_id = {new}")
        op.execute(f"UPDATE app.merchant_rules SET category_id = {old} WHERE category_id = {new}")
    op.execute("DELETE FROM budget.categories WHERE id IN (45, 46, 47)")
