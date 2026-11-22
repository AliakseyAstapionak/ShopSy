"""Добавил поле роли

Revision ID: 7cfcd745afe6
Revises: 24cf15b0dee7
Create Date: 2026-11-18 12:33:20.961407

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7cfcd745afe6'
down_revision: Union[str, Sequence[str], None] = '24cf15b0dee7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'users', 
        sa.Column(
            'role', 
            sa.String(length=20), 
            nullable=False, 
            server_default='CUSTOMER' 
        )
    )


def downgrade() -> None:
    op.drop_column('users', 'role')