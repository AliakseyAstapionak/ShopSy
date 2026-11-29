"""добавил количество товара

Revision ID: 9c1e4a7b2d35
Revises: 5f2a9c7d1b3e
Create Date: 2026-11-29 18:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9c1e4a7b2d35'
down_revision: Union[str, Sequence[str], None] = '5f2a9c7d1b3e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # У уже созданных товаров остаток будет 0 (их нельзя заказать, пока продавец не укажет количество).
    # Хотите сразу дать им запас — поменяйте server_default='0' на нужное число, например '100'.
    op.add_column('products', sa.Column('stock', sa.Integer(), server_default='0', nullable=False))
    op.create_check_constraint('ck_products_stock_non_negative', 'products', 'stock >= 0')


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('ck_products_stock_non_negative', 'products', type_='check')
    op.drop_column('products', 'stock')
