import json
import uuid
from datetime import datetime, timezone
from app.models import OrderStatus
from decimal import Decimal

import aio_pika
from aio_pika.abc import AbstractExchange


ON_ORDER_CREATED_ROUTING_KEY='orders.created'

class EventPublisher:
    def __init__(self, exchange: AbstractExchange):
        self._exchange = exchange

    async def publish_event(
        self, routing_key: str, event_id: str, data: dict,
        occurred_at: datetime | None = None,
    ):
        body = {
            "event_id": event_id,
            "event_type": routing_key,
            "occurred_at": (occurred_at or datetime.now(timezone.utc)).isoformat(),
            **data,
        }
        await self._exchange.publish(
            aio_pika.Message(
                body=json.dumps(body).encode(),
                content_type="application/json",
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                message_id=event_id,
            ),
            routing_key=routing_key,
        )


