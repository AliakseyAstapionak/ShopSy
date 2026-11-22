import logging
from datetime import datetime

from aio_pika.abc import AbstractIncomingMessage
from pydantic import BaseModel, ValidationError
from sqlalchemy.dialects.postgresql import insert
from app.database import async_session
from app.models import NotificationLevelEnum, NotificationModel, NotificationTypeEnum

logger = logging.getLogger(__name__)


class BaseEvent(BaseModel):
    event_id: str
    event_type: str
    occurred_at: datetime

class UserLoggedInEvent(BaseEvent):
    user_id: int
    ip: str
    user_agent: str

class RegistrateAsProviderEvent(BaseEvent):
    user_id: int



async def handle_users_event(message: AbstractIncomingMessage) -> None:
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

async def on_user_logged_in(body: bytes) -> None:
    event = UserLoggedInEvent.model_validate_json(body)
# создам потом функцию в NotificationsRepo
    stmt = (
        insert(NotificationModel)
        .values(
            event_id=event.event_id,
            user_id=event.user_id,
            event_type=NotificationTypeEnum.USER_LOGGED_IN,
            level=NotificationLevelEnum.WARNING,
            title="Новый вход в аккаунт",
            text=f"IP: {event.ip}. Устройство: {event.user_agent}",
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


async def on_registrate_as_provider(body: bytes) -> None:
    event = RegistrateAsProviderEvent.model_validate_json(body)
    stmt = (
        insert(NotificationModel)
        .values(
            event_id=event.event_id,
            user_id=event.user_id,
            event_type=NotificationTypeEnum.REGISTRATE_AS_PROViDER, 
            level=NotificationLevelEnum.INFO, 
            title="Регистрация продавца завершена",
            text="Вы успешно прошли регистрацию как продавец.",
        )
        .on_conflict_do_nothing(index_elements=["event_id"])
        .returning(NotificationModel.id)
    )
    async with async_session() as db:
        result = await db.execute(stmt)
        await db.commit()

    if result.scalar_one_or_none() is not None:
        logger.info(
            "Provider registration notification created, event_id=%s user_id=%s",
            event.event_id,
            event.user_id,
        )
    else:
        logger.info("Duplicate event skipped, event_id=%s", event.event_id)