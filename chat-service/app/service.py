import time
from collections import deque

from sqlalchemy.ext.asyncio import AsyncSession

from app.hub import ConnectionHub
from app.models import ConversationModel, MessageModel
from app.repositories import ConversationRepo, MessageRepo

RATE_LIMIT_MESSAGES = 10     
RATE_LIMIT_WINDOW_SEC = 10    

_recent_sends: dict[int, deque[float]] = {}


class ChatError(Exception):
    """Ошибка, текст которой можно показать пользователю."""


def message_dict(m: MessageModel) -> dict:
    return {
        "id": m.id,
        "conversation_id": m.conversation_id,
        "sender_id": m.sender_id,
        "text": m.text,
        "created_at": m.created_at.isoformat(),
        "read_at": m.read_at.isoformat() if m.read_at else None,
    }


def conversation_dict(c: ConversationModel) -> dict:
    return {
        "id": c.id,
        "product_id": c.product_id,
        "product_name": c.product_name,
        "buyer_id": c.buyer_id,
        "seller_id": c.seller_id,
        "last_message_at": c.last_message_at.isoformat() if c.last_message_at else None,
        "last_message_text": c.last_message_text,
    }


def peer_of(conv: ConversationModel, user_id: int) -> int:
    """Собеседник: тот, кто в диалоге не «я»."""
    return conv.seller_id if conv.buyer_id == user_id else conv.buyer_id


def allow_send(user_id: int) -> bool:
    """Не больше RATE_LIMIT_MESSAGES сообщений за RATE_LIMIT_WINDOW_SEC секунд."""
    now = time.monotonic()
    times = _recent_sends.setdefault(user_id, deque())
    while times and times[0] <= now - RATE_LIMIT_WINDOW_SEC:
        times.popleft()
    if len(times) >= RATE_LIMIT_MESSAGES:
        return False
    times.append(now)
    return True


async def _get_my_conversation(conversation_id: int, user_id: int, db: AsyncSession) -> ConversationModel:
    conv = await ConversationRepo.get_by_id(conversation_id, db)
    if conv is None or user_id not in (conv.buyer_id, conv.seller_id):
        raise ChatError("Диалог не найден")
    return conv


async def send_message(
    *,
    db: AsyncSession,
    hub: ConnectionHub,
    sender_id: int,
    conversation_id: int,
    text: str,
    client_id: str | None = None,
) -> MessageModel:
    conv = await _get_my_conversation(conversation_id, sender_id, db)

    if not allow_send(sender_id):
        raise ChatError("Слишком много сообщений подряд. Подождите немного")

    message = await MessageRepo.add_message(
        conversation_id=conv.id, sender_id=sender_id, text=text, db=db
    )
    await db.refresh(conv)

    recipient_id = peer_of(conv, sender_id)
    unread_total = await MessageRepo.unread_total(user_id=recipient_id, db=db)

    base = {
        "type": "message",
        "conversation_id": conv.id,
        "conversation": conversation_dict(conv),
        "message": message_dict(message),
    }
    await hub.send([sender_id], {**base, "client_id": client_id})
    await hub.send([recipient_id], {**base, "unread_total": unread_total})

    return message


async def mark_read(
    *,
    db: AsyncSession,
    hub: ConnectionHub,
    user_id: int,
    conversation_id: int,
) -> tuple[int, int]:
    conv = await _get_my_conversation(conversation_id, user_id, db)

    updated = await MessageRepo.mark_read(conversation_id=conv.id, user_id=user_id, db=db)
    unread_total = await MessageRepo.unread_total(user_id=user_id, db=db)

    if updated:
        await hub.send([peer_of(conv, user_id)], {
            "type": "read",
            "conversation_id": conv.id,
        })
        await hub.send([user_id], {
            "type": "unread",
            "conversation_id": conv.id,
            "unread_total": unread_total,
        })
    return updated, unread_total