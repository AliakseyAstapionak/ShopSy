import logging
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from aio_pika.abc import AbstractIncomingMessage
from pydantic import BaseModel, ValidationError
from sqlalchemy.dialects.postgresql import insert
from app.config import appsettings
from app.models import PaymentModel, PaymentStatusEnum
from app.database import async_session
from app.publish_events import EventPublisher

logger = logging.getLogger(__name__)

PAYMENT_TTL = timedelta(minutes=15)
PAYMENT_CURRENCY = "BYN"

class BaseEvent(BaseModel):
    event_id: str
    event_type: str
    occurred_at: datetime

class OrderCreatedEvent(BaseEvent):
    order_id: int
    user_id: int
    status: str
    total: Decimal

def build_pay_url(token: str) -> str:
    # страница оплаты — статика фронтенда в api-gateway
    return f"{appsettings.PUBLIC_URL}/pay.html?token={token}"

# TODO не забыть что total пока что str чтобы json работал
async def handle_orders_event(message: AbstractIncomingMessage, publisher: EventPublisher) -> None:
    from app.events_handler.handler_dict import EVENT_HANDLER
    async with message.process(requeue=False):
        handler = EVENT_HANDLER.get(str(message.routing_key))
        if handler is None:
            logger.warning("No handler for routing_key=%s, message dropped", message.routing_key)
            return
        try:
            await handler(message.body, publisher)
        except ValidationError:
            logger.exception(
                "Invalid event dropped, routing_key=%s body=%r",
                message.routing_key,
                message.body[:200],
            )
        except Exception:
            logger.exception("Failed to handle event, routing_key=%s", message.routing_key)
            raise

async def on_order_created(body: bytes, publisher: EventPublisher) -> None:
    event = OrderCreatedEvent.model_validate_json(body)   # невалидное → ValidationError
    stmt = (
        insert(PaymentModel)
        .values(
            order_id=event.order_id,
            user_id=event.user_id,
            amount=event.total,
            currency=PAYMENT_CURRENCY,
            status=PaymentStatusEnum.pending,
            pay_token=secrets.token_urlsafe(32),
            expires_at=datetime.now(timezone.utc) + PAYMENT_TTL,
        )
        .on_conflict_do_nothing(index_elements=["order_id"])
        .returning(PaymentModel.id, PaymentModel.pay_token, PaymentModel.expires_at)
    )

    async with async_session() as session:
        row = (await session.execute(stmt)).first()
        await session.commit()

    if row is None:
        logger.info(
            "Payment for order_id=%s already exists, skipped (event_id=%s)",
            event.order_id, event.event_id,
        )
        return

    payment_id, pay_token, expires_at = row

    await publisher.on_payment_created(
        order_id=event.order_id,
        user_id=event.user_id,
        payment_id=payment_id,
        amount=event.total,
        currency=PAYMENT_CURRENCY,
        pay_url=build_pay_url(pay_token),
        expires_at=expires_at,
    )
    logger.info("Payment %s created for order_id=%s", payment_id, event.order_id)
