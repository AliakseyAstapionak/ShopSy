from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import NotificationModel


class NotificationRepo:

    @staticmethod
    async def get_all_notifications(db: AsyncSession, unread_only: bool = False) -> list[NotificationModel]:
        q = select(NotificationModel).order_by(NotificationModel.id.desc())
        if unread_only:
            q = q.where(NotificationModel.is_read.is_(False))
        res = await db.execute(q)
        return list(res.scalars().all())

    @staticmethod
    async def get_user_notifications(
        db: AsyncSession, user_id: int, unread_only: bool = False
    ) -> list[NotificationModel]:
        q = (
            select(NotificationModel)
            .where(NotificationModel.user_id == user_id)
            .order_by(NotificationModel.id.desc())
        )
        if unread_only:
            q = q.where(NotificationModel.is_read.is_(False))
        res = await db.execute(q)
        return list(res.scalars().all())

    @staticmethod
    async def count_unread(db: AsyncSession, user_id: int) -> int:
        q = select(func.count()).select_from(NotificationModel).where(
            NotificationModel.user_id == user_id,
            NotificationModel.is_read.is_(False),
        )
        return int(await db.scalar(q) or 0)

    @staticmethod
    async def mark_read(db: AsyncSession, user_id: int, notification_id: int) -> NotificationModel | None:
        n = await db.scalar(
            select(NotificationModel)
            .where(NotificationModel.id == notification_id, NotificationModel.user_id == user_id)
        )
        if n is None:
            return None
        if not n.is_read:
            n.is_read = True
            n.read_at = func.now()
            await db.commit()
            await db.refresh(n)
        return n

    @staticmethod
    async def mark_all_read(db: AsyncSession, user_id: int) -> int:
        res = await db.execute(
            update(NotificationModel)
            .where(NotificationModel.user_id == user_id, NotificationModel.is_read.is_(False))
            .values(is_read=True, read_at=func.now())
            .execution_options(synchronize_session=False)
        )
        await db.commit()
        return res.rowcount or 0
