import logging
from datetime import datetime

from aio_pika.abc import AbstractIncomingMessage
from pydantic import BaseModel, ValidationError
from sqlalchemy.dialects.postgresql import insert
from app.models import NotificationModel, NotificationTypeEnum, NotificationLevelEnum
from app.database import async_session
from decimal import Decimal

logger = logging.getLogger(__name__)

class BaseEvent(BaseModel):
    event_id: str
    event_type: str
    occurred_at: datetime

class OrderCreatedEvent(BaseEvent):
    order_id: int
    user_id: int
    status: str
    total: Decimal

async def handle_orders_event(message: AbstractIncomingMessage) -> None:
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

async def on_order_created(body: bytes):
    event = OrderCreatedEvent.model_validate_json(body)
    stmt = (
        insert(NotificationModel)
        .values(
            event_id=event.event_id,
            user_id=event.user_id,
            event_type=NotificationTypeEnum.ORDER_CREATED,
            level=NotificationLevelEnum.INFO,
            title="Заказ оформлен",
            text=f"Вы успешно оформили заказ {event.order_id}",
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
