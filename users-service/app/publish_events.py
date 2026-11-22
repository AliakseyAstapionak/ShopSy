import json
import uuid
from datetime import datetime, timezone

import aio_pika
from aio_pika.abc import AbstractExchange

LOGGED_IN_ROUTING_KEY = "user.logged_in"
REGISTRATE_AS_PROVIDER = "user.registrate_as_provider"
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

    async def user_logged_in(self, user_id: int, ip: str, user_agent: str) -> None:
        await self.publish_event(
            LOGGED_IN_ROUTING_KEY,
            {"user_id": user_id, "ip": ip, "user_agent": user_agent},
        )

    async def user_registrate_as_provider(self, user_id: int) -> None:
        await self.publish_event(
            REGISTRATE_AS_PROVIDER,
            {"user_id": user_id}
        )