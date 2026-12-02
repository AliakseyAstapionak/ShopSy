"""Добавил индекс 

Revision ID: 671b224c2969
Revises: 47058f1abb22
Create Date: 2026-12-01 22:06:35.635635

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '671b224c2969'
down_revision: Union[str, Sequence[str], None] = '47058f1abb22'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade():
    op.create_index("ix_messages_unread", "messages", ["conversation_id", "sender_id"],
                    postgresql_where=sa.text("read_at IS NULL"))
    op.create_check_constraint("ck_messages_text_length", "messages",
                               "char_length(text) BETWEEN 1 AND 2000")

def downgrade():
    op.drop_constraint("ck_messages_text_length", "messages")
    op.drop_index("ix_messages_unread", table_name="messages")
