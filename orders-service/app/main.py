import asyncio
from contextlib import asynccontextmanager, suppress
from fastapi import FastAPI
from app.publish_events import EventPublisher
from app.rabbitmq import connect_rabbitmq, declare_exchange, declare_queue
from app.events_handler import handle_payments_event
from app.models import PaymentEventTypeEnum
from app.config import urlsettings
from app.client import CatalogClient
from app.database import engine
from app.relay import outbox_relay_loop
from app.api.basket import router as basket_router
from app.api.orders import router as orders_router
from app.api.seller import router as seller_router
from app.api.internal import router as internal_router

PAYMENTS_QUEUE_NAME = 'orders.payments_queue'



@asynccontextmanager
async def lifespan(app: FastAPI):
    connection = await connect_rabbitmq()
    channel = await connection.channel()
    exchange = await declare_exchange(channel)
    app.state.catalog = CatalogClient(urlsettings.CATALOG_URL)
    app.state.publisher = EventPublisher(exchange)

    payments_queue = await declare_queue(
        channel, exchange,
        PAYMENTS_QUEUE_NAME,
        [
            PaymentEventTypeEnum.PAYMENT_SUCCEEDED,
            PaymentEventTypeEnum.PAYMENT_EXPIRED,
        ]
    )
    await payments_queue.consume(handle_payments_event)
    relay_task = asyncio.create_task(outbox_relay_loop(app.state.publisher))

    yield

    relay_task.cancel()
    await app.state.catalog.close()
    await connection.close()
    await engine.dispose()


app = FastAPI(lifespan=lifespan)
app.include_router(basket_router)
app.include_router(orders_router)
app.include_router(seller_router)
app.include_router(internal_router)
