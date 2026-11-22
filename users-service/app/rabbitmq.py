import aio_pika
from aio_pika.abc import AbstractChannel, AbstractConnection, AbstractExchange, ExchangeType
from app.config import rabbitmqsettings

EXCHANGE_NAME='events'


async def connect_rabbitmq() -> AbstractConnection:
    return await aio_pika.connect_robust(url=rabbitmqsettings.RABBIT_URL)

async def declare_exchange(channel: AbstractChannel) -> AbstractExchange:
    return await channel.declare_exchange(
        EXCHANGE_NAME,
        type=ExchangeType.DIRECT,
        durable=True
    )

