import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import update

from app.database import async_session
from app.models import PaymentModel, PaymentStatusEnum
from app.publish_events import EventPublisher

logger = logging.getLogger(__name__)

EXPIRE_INTERVAL_SECONDS = 30


async def expire_overdue_payments(publisher: EventPublisher) -> int:
    stmt = (
        update(PaymentModel)
        .where(
            PaymentModel.status == PaymentStatusEnum.pending.value,
            PaymentModel.expires_at <= datetime.now(timezone.utc),
        )
        .values(status=PaymentStatusEnum.expired.value)
        .returning(PaymentModel.id, PaymentModel.order_id, PaymentModel.user_id)
        .execution_options(synchronize_session=False)
    )

    async with async_session() as session:
        rows = (await session.execute(stmt)).all()

        # сначала публикуем, потом коммитим: если брокер недоступен, будет rollback,
        # платежи останутся pending и обработаются на следующем проходе
        for payment_id, order_id, user_id in rows:
            await publisher.on_payment_expired(
                order_id=order_id,
                user_id=user_id,
                payment_id=payment_id,
            )
        await session.commit()

    return len(rows)


async def expire_payments_loop(publisher: EventPublisher) -> None:
    while True:
        try:
            count = await expire_overdue_payments(publisher)
            if count:
                logger.info("Expired %s overdue payments", count)
        except Exception:
            # цикл не должен умирать из-за одной ошибки (БД, брокер)
            logger.exception("Failed to expire overdue payments")
        await asyncio.sleep(EXPIRE_INTERVAL_SECONDS)
