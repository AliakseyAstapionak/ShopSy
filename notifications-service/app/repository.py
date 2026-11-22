from sqlalchemy.ext.asyncio import AsyncSession
from app.models import NotificationModel
from sqlalchemy import select


class NotificationRepo:

    @staticmethod
    async def get_all_notifications(db: AsyncSession) -> list[NotificationModel]:
        q = select(NotificationModel)
        res = await db.execute(q)
        return list(res.scalars().all())
