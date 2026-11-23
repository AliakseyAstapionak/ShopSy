import json
import uuid
from datetime import datetime, timezone

import aio_pika
from aio_pika.abc import AbstractExchange


class EventPublisher:
    def __init__(self, exchange: AbstractExchange):
        self._exchange = exchange

    async def publish_event(self, routing_key: str, data: dict):
        event_id = str(uuid.uuid4())
        body = {
            "event_id": event_id,
            "event_type": routing_key,
            "occurred_at": datetime.now(timezone.utc).isoformat(),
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
