import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import aio_pika
from aio_pika.abc import AbstractExchange


ON_PAYMENT_CREATED_ROUTING_KEY='payment.created'
ON_PAYMENT_SUCCEEDED_ROUTING_KEY='payment.succeeded'
ON_PAYMENT_EXPIRED_ROUTING_KEY='payment.expired'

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

    async def on_payment_created(
        self,
        order_id: int,
        user_id: int,
        payment_id: int,
        amount: Decimal,
        currency: str,
        pay_url: str,
        expires_at: datetime,
    ):
        await self.publish_event(
            ON_PAYMENT_CREATED_ROUTING_KEY,
            {
                "order_id": order_id,
                "user_id": user_id,
                "payment_id": payment_id,
                "amount": str(amount),
                "currency": currency,
                "pay_url": pay_url,
                "expires_at": expires_at.isoformat(),
            },
        )

    async def on_payment_succeeded(
        self,
        order_id: int,
        user_id: int,
        payment_id: int,
        amount: Decimal,
        currency: str,
        paid_at: datetime,
    ):
        await self.publish_event(
            ON_PAYMENT_SUCCEEDED_ROUTING_KEY,
            {
                "order_id": order_id,
                "user_id": user_id,
                "payment_id": payment_id,
                "amount": str(amount),
                "currency": currency,
                "paid_at": paid_at.isoformat(),
            },
        )

    async def on_payment_expired(
        self,
        order_id: int,
        user_id: int,
        payment_id: int,
    ):
        await self.publish_event(
            ON_PAYMENT_EXPIRED_ROUTING_KEY,
            {
                "order_id": order_id,
                "user_id": user_id,
                "payment_id": payment_id,
            },
        )
