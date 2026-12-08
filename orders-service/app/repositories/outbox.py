import json
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import OutboxModel


def _json_default(obj):
    if isinstance(obj, Decimal):
        return str(obj)  # деньги передаём строкой, чтобы не потерять точность
    if isinstance(obj, datetime):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


class OutboxRepo:

    @staticmethod
    async def add_event(
        db: AsyncSession,
        routing_key: str,
        payload: dict,
        event_id: str | None = None,
    ) -> OutboxModel:
        event = OutboxModel(
            event_id=event_id or str(uuid.uuid4()),
            routing_key=routing_key,
            payload=json.dumps(payload, default=_json_default, ensure_ascii=False),
        )
        db.add(event)
        await db.flush()
        return event
