from sqlalchemy.ext.asyncio import AsyncSession
from app.models import MessageModel, ConversationModel
from sqlalchemy import update, func, select, or_


class MessageRepo:

    @staticmethod
    async def add_message(
        conversation_id: int, sender_id: int, text: str, db: AsyncSession
    ) -> MessageModel:
        """Сообщение + обновление диалога в ОДНОЙ транзакции (один commit)."""
        message = MessageModel(
            conversation_id=conversation_id, sender_id=sender_id, text=text
        )
        db.add(message)

        await db.execute(
            update(ConversationModel)
            .where(ConversationModel.id == conversation_id)
            .values(
                last_message_at=func.now(),
                last_message_text=text[:200], 
            )
        )
        await db.commit()
        await db.refresh(message)  
        return message

    @staticmethod
    async def get_messages(
        conversation_id: int,
        limit: int,
        before_id: int | None,
        db: AsyncSession,
    ) -> tuple[list[MessageModel], bool]:
        query = select(MessageModel).where(
            MessageModel.conversation_id == conversation_id
        )

        if before_id is not None:
            query = query.where(MessageModel.id < before_id)

        query = query.order_by(MessageModel.id.desc()).limit(limit + 1)

        result = await db.execute(query)
        rows = list(result.scalars().all())

        has_more = len(rows) > limit
        rows = rows[:limit] 

        return rows, has_more

    @staticmethod
    async def mark_read(conversation_id: int, user_id: int, db: AsyncSession) -> int:
        res = await db.execute(
            update(MessageModel)
            .where(MessageModel.conversation_id == conversation_id,
                MessageModel.sender_id != user_id,
                MessageModel.read_at.is_(None))
            .values(read_at=func.now())
        )
        await db.commit()
        return res.rowcount

    @staticmethod
    async def unread_total(user_id: int, db: AsyncSession) -> int:
        return await db.scalar(
            select(func.count()).select_from(MessageModel)
            .join(ConversationModel, ConversationModel.id == MessageModel.conversation_id)
            .where(MessageModel.read_at.is_(None),
                MessageModel.sender_id != user_id,
                or_(ConversationModel.buyer_id == user_id,
                    ConversationModel.seller_id == user_id))
        ) or 0

    @staticmethod
    async def unread_by_conversation(user_id: int, ids: list[int], db: AsyncSession) -> dict[int, int]:
        if not ids:
            return {}
        rows = await db.execute(
            select(MessageModel.conversation_id, func.count())
            .where(MessageModel.conversation_id.in_(ids),
                MessageModel.sender_id != user_id,
                MessageModel.read_at.is_(None))
            .group_by(MessageModel.conversation_id)
        )
        return dict(rows.all())