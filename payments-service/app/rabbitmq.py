import aio_pika
from aio_pika.abc import AbstractChannel, AbstractConnection, AbstractExchange, ExchangeType, AbstractQueue
from app.config import rabbitmqsettings
from typing import List

EXCHANGE_NAME='events'


async def connect_rabbitmq() -> AbstractConnection:
    return await aio_pika.connect_robust(url=rabbitmqsettings.RABBIT_URL)

async def declare_exchange(channel: AbstractChannel) -> AbstractExchange:
    return await channel.declare_exchange(
        EXCHANGE_NAME,
        type=ExchangeType.DIRECT,
        durable=True
    )


async def declare_queue(
    channel,
    exchange,
    queue_name: str,
    routing_keys: str | List[str],
) -> AbstractQueue:
    queue = await channel.declare_queue(queue_name, durable=True)
    keys = [routing_keys] if isinstance(routing_keys, str) else routing_keys
    for key in keys:
        await queue.bind(exchange, routing_key=key)
    return queue
