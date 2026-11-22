import json
import uuid
from datetime import datetime, timezone

import aio_pika
from aio_pika.abc import AbstractExchange


PRODUCT_CREATED_ROUTING_KEY='product.created'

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

    async def product_created(self, product_id: int, user_id: int, name: str) -> None:
        await self.publish_event(
            routing_key=PRODUCT_CREATED_ROUTING_KEY,
            data={'product_id': product_id, 'user_id': user_id, 'name': name}
        )

