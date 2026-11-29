"""привёл категории товаров к словарю

Revision ID: a41d7e8c2f60
Revises: 9c1e4a7b2d35
Create Date: 2026-11-29 21:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.categories import OTHER_CATEGORY, normalize_category


# revision identifiers, used by Alembic.
revision: str = 'a41d7e8c2f60'
down_revision: Union[str, Sequence[str], None] = '9c1e4a7b2d35'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Старые свободные категории: совпавшие со словарём (без учёта регистра) — нормализуем, остальные — «Другое»."""
    conn = op.get_bind()
    for (old,) in conn.execute(sa.text("SELECT DISTINCT type FROM products")).fetchall():
        new = normalize_category(old) or OTHER_CATEGORY
        if new != old:
            conn.execute(sa.text("UPDATE products SET type = :new WHERE type = :old"), {"new": new, "old": old})


def downgrade() -> None:
    """Прежние значения не восстановить — оставляем как есть."""
    pass
