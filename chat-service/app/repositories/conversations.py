
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_
from sqlalchemy.dialects.postgresql import insert
from app.models import ConversationModel


class ConversationRepo:

    @staticmethod
    async def get_conversation_by_product_and_buyer(product_id: int, buyer_id: int, db: AsyncSession) -> ConversationModel | None:
        q = select(ConversationModel).where(ConversationModel.product_id == product_id, ConversationModel.buyer_id == buyer_id)
        res = await db.execute(q)
        return res.scalar_one_or_none()


    @staticmethod
    async def get_by_id(conversation_id: int, db: AsyncSession) -> ConversationModel | None:
        return await db.get(ConversationModel, conversation_id)


    @staticmethod
    async def insert_if_absent(
        product_id: int,
        product_name: str,
        seller_id: int,
        buyer_id: int,
        db: AsyncSession,
    ) -> ConversationModel | None:
        """Вставляет диалог. Если такая пара (product_id, buyer_id) уже есть,
        БД ничего не вставит и вернётся None (гонка запросов)."""
        stmt = (
            insert(ConversationModel)
            .values(
                product_id=product_id,
                product_name=product_name[:100],  # колонка String(100)
                seller_id=seller_id,
                buyer_id=buyer_id,
            )
            .on_conflict_do_nothing(constraint="uq_conversations_product_buyer")
            .returning(ConversationModel)
        )
        result = await db.execute(stmt)
        conversation = result.scalar_one_or_none()
        await db.commit()
        return conversation

    @staticmethod
    async def get_user_conversations(
        user_id: int, limit: int, offset: int, db: AsyncSession
    ) -> list[ConversationModel]:
        result = await db.execute(
            select(ConversationModel)
            .where(
                or_(
                    ConversationModel.buyer_id == user_id,
                    ConversationModel.seller_id == user_id,
                ),
                ConversationModel.last_message_at.is_not(None),
            )
            .order_by(
                ConversationModel.last_message_at.desc(),
                ConversationModel.id.desc(),
            )
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())