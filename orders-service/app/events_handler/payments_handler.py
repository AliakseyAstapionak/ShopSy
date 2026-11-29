import logging
from datetime import datetime

from aio_pika.abc import AbstractIncomingMessage
from pydantic import BaseModel, ValidationError
from sqlalchemy import update, select
from app.models import OrderModel, OrderStatus, OrderItemModel
from app.database import async_session
from app.client import CatalogClient
from app.config import urlsettings

logger = logging.getLogger(__name__)

# заказ можно оплатить или отменить только пока он ждёт оплаты
AWAITING_PAYMENT_STATUSES = (OrderStatus.NEW.value, OrderStatus.PENDING.value)


class BaseEvent(BaseModel):
    event_id: str
    event_type: str
    occurred_at: datetime

class PaymentSucceededEvent(BaseEvent):
    order_id: int
    user_id: int
    payment_id: int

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


async def on_payment_succeeded(body: bytes) -> None:
    event = PaymentSucceededEvent.model_validate_json(body)
    # статус меняется только у заказа, который ждёт оплаты: повторное сообщение ничего не сломает
    stmt = (
        update(OrderModel)
        .where(
            OrderModel.id == event.order_id,
            OrderModel.user_id == event.user_id,
            OrderModel.status.in_(AWAITING_PAYMENT_STATUSES),
        )
        .values(status=OrderStatus.PAID.value)
        .returning(OrderModel.id)
        .execution_options(synchronize_session=False)
    )
    async with async_session() as db:
        result = await db.execute(stmt)
        await db.commit()

    if result.scalar_one_or_none() is not None:
        logger.info(
            "Order paid, order_id=%s payment_id=%s event_id=%s",
            event.order_id, event.payment_id, event.event_id,
        )
    else:
        logger.warning(
            "Order not marked as paid (duplicate event or order is not awaiting payment), "
            "order_id=%s payment_id=%s event_id=%s",
            event.order_id, event.payment_id, event.event_id,
        )


async def on_payment_expired(body: bytes) -> None:
    event = PaymentExpiredEvent.model_validate_json(body)
    stmt = (
        update(OrderModel)
        .where(
            OrderModel.id == event.order_id,
            OrderModel.user_id == event.user_id,
            OrderModel.status.in_(AWAITING_PAYMENT_STATUSES),
        )
        .values(status=OrderStatus.CANCELLED.value)
        .returning(OrderModel.id)
        .execution_options(synchronize_session=False)
    )
    catalog = CatalogClient(urlsettings.CATALOG_URL)
    try:
        async with async_session() as db:
            order_id = (await db.execute(stmt)).scalar_one_or_none()
            if order_id is not None:
                rows = (await db.execute(
                    select(OrderItemModel.product_id, OrderItemModel.quantity)
                    .where(OrderItemModel.order_id == order_id)
                )).all()
                await catalog.release_stock({r.product_id: r.quantity for r in rows})
            await db.commit()
    finally:
        await catalog.close()

    if order_id is not None:
        logger.info(
            "Order cancelled, payment expired, stock returned, order_id=%s payment_id=%s event_id=%s",
            event.order_id, event.payment_id, event.event_id,
        )
    else:
        logger.info(
            "Order not cancelled (duplicate event or order is not awaiting payment), "
            "order_id=%s payment_id=%s event_id=%s",
            event.order_id, event.payment_id, event.event_id,
        )
