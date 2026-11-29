import logging
from datetime import datetime, timezone
from decimal import Decimal

from aio_pika.abc import AbstractIncomingMessage
from pydantic import BaseModel, ValidationError
from sqlalchemy.dialects.postgresql import insert
from app.database import async_session
from app.models import NotificationLevelEnum, NotificationModel, NotificationTypeEnum

logger = logging.getLogger(__name__)

CURRENCY_SYMBOLS = {"BYN": "Br"}   


def _cur(code: str) -> str:
    return CURRENCY_SYMBOLS.get(code, code)


class BaseEvent(BaseModel):
    event_id: str
    event_type: str
    occurred_at: datetime

class PaymentCreatedEvent(BaseEvent):
    order_id: int
    user_id: int
    payment_id: int
    amount: Decimal
    currency: str
    pay_url: str
    expires_at: datetime

class PaymentSucceededEvent(BaseEvent):
    order_id: int
    user_id: int
    payment_id: int
    amount: Decimal
    currency: str
    paid_at: datetime

class PaymentExpiredEvent(BaseEvent):
    order_id: int
    user_id: int
    payment_id: int


async def handle_payments_event(message: AbstractIncomingMessage) -> None:
    from app.events_handler.handler_dict import EVENT_HANDLER
    async with message.process(requeue=False):
        handler = EVENT_HANDLER.get(str(message.routing_key))
        if handler is None:
            logger.warning("No handler for routing_key=%s, message dropped", message.routing_key)
            return
        try:
            await handler(message.body)
        except ValidationError:
            logger.exception(
                "Invalid event dropped, routing_key=%s body=%r",
                message.routing_key,
                message.body[:200],
            )
        except Exception:
            logger.exception("Failed to handle event, routing_key=%s", message.routing_key)
            raise


async def on_payment_created(body: bytes) -> None:
    event = PaymentCreatedEvent.model_validate_json(body)
    expires_at = event.expires_at.astimezone(timezone.utc)
    stmt = (
        insert(NotificationModel)
        .values(
            event_id=event.event_id,
            user_id=event.user_id,
            event_type=NotificationTypeEnum.PAYMENT_CREATED,
            level=NotificationLevelEnum.INFO,
            title="Заказ ожидает оплаты",
            text=(
                f"Оплатите заказ {event.order_id} на сумму {event.amount:.2f} {_cur(event.currency)} "
                f"до {expires_at:%d.%m.%Y %H:%M} (UTC). Ссылка для оплаты: {event.pay_url}"
            ),
        )
        .on_conflict_do_nothing(index_elements=["event_id"])
        .returning(NotificationModel.id)
    )
    async with async_session() as db:
        result = await db.execute(stmt)
        await db.commit()

    if result.scalar_one_or_none() is not None:
        logger.info("Notification created, event_id=%s user_id=%s", event.event_id, event.user_id)
    else:
        logger.info("Duplicate event skipped, event_id=%s", event.event_id)


async def on_payment_succeeded(body: bytes) -> None:
    event = PaymentSucceededEvent.model_validate_json(body)
    stmt = (
        insert(NotificationModel)
        .values(
            event_id=event.event_id,
            user_id=event.user_id,
            event_type=NotificationTypeEnum.PAYMENT_SUCCEEDED,
            level=NotificationLevelEnum.SUCCESS,
            title="Оплата прошла успешно",
            text=f"Заказ {event.order_id} оплачен. Сумма: {event.amount:.2f} {_cur(event.currency)}",
        )
        .on_conflict_do_nothing(index_elements=["event_id"])
        .returning(NotificationModel.id)
    )
    async with async_session() as db:
        result = await db.execute(stmt)
        await db.commit()

    if result.scalar_one_or_none() is not None:
        logger.info("Notification created, event_id=%s user_id=%s", event.event_id, event.user_id)
    else:
        logger.info("Duplicate event skipped, event_id=%s", event.event_id)


async def on_payment_expired(body: bytes) -> None:
    event = PaymentExpiredEvent.model_validate_json(body)
    stmt = (
        insert(NotificationModel)
        .values(
            event_id=event.event_id,
            user_id=event.user_id,
            event_type=NotificationTypeEnum.PAYMENT_EXPIRED,
            level=NotificationLevelEnum.WARNING,
            title="Время на оплату истекло",
            text=f"Заказ {event.order_id} не был оплачен вовремя",
        )
        .on_conflict_do_nothing(index_elements=["event_id"])
        .returning(NotificationModel.id)
    )
    async with async_session() as db:
        result = await db.execute(stmt)
        await db.commit()

    if result.scalar_one_or_none() is not None:
        logger.info("Notification created, event_id=%s user_id=%s", event.event_id, event.user_id)
    else:
        logger.info("Duplicate event skipped, event_id=%s", event.event_id)
